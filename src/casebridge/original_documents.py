"""Register of clients' original documents held by the clinic.

Operations only. When a client leaves an original passport, birth
certificate or similar document with the clinic, it is registered
here with a reference, where it is stored, and when it is due back.
Every movement (received, moved, returned, lost, found) is a custody
event by a named staff member. Return requires a recorded identity
check and who it was returned to; an original past its due-return
date, or recorded lost, stays visible on the report until resolved.
Descriptions, storage locations and returned-to names never export
as a CSV register, and audit details carry the kind only.
"""

from datetime import date

from . import helpers, listing, validation
from .entries import Conn, Record, days_since, iso_or_none
from .errors import RuleError, StateError, ValidationError
from .store import Store

DOCUMENT_KINDS = tuple(
    "passport birth_certificate marriage_certificate identity_card bank_statement "
    "court_order deed other".split()
)
DOCUMENT_STATUSES = ("held", "returned", "lost")
EVENT_KINDS = ("received", "moved", "returned", "lost", "found")


def _event(
    conn: Conn,
    actor: str,
    *,
    document_id: int,
    kind: str,
    staff_id: int,
    day: date,
    location: str = "",
    identity_checked: bool = False,
    note: str = "",
) -> int:
    event_id = helpers.insert_audited(
        conn,
        actor,
        "document_custody_events",
        "originals.custody",
        document_id=document_id,
        kind=kind,
        staff_id=staff_id,
        occurred_on=day.isoformat(),
        location=location,
        identity_checked=1 if identity_checked else 0,
        note=note,
        audit_detail=kind,
    )
    return event_id


def _document_flags(conn: Conn, document: Record, day: date, document_id: int) -> None:
    document["received_by_name"] = str(
        helpers.get_row(conn, "staff", int(document["received_by_staff_id"]))["name"]
    )
    events = helpers.select_rows(
        conn,
        "document_custody_events WHERE document_id = ? ORDER BY occurred_on, id",
        (document_id,),
    )
    for event in events:
        event["staff_name"] = helpers.row_name(conn, "staff", event["staff_id"])
        event["identity_checked"] = bool(event["identity_checked"])
    document["custody_events"] = events
    document["event_count"] = len(events)
    received = date.fromisoformat(str(document["received_on"]))
    document["days_held"] = (
        (day - received).days if document["status"] in ("held", "lost") else None
    )
    document["overdue_return"] = bool(
        document["status"] == "held"
        and document["due_return_on"]
        and str(document["due_return_on"]) < day.isoformat()
    )
    document["days_overdue"] = (
        days_since(document, "due_return_on", day) if document["overdue_return"] else 0
    )


document_detail = listing.detail_maker("original_documents", _document_flags, id_name="document_id")


def register_document(
    store: Store,
    actor: str,
    *,
    reference: str,
    kind: str,
    received_by_staff_id: int,
    description: str = "",
    matter_id: int | None = None,
    person_id: int | None = None,
    received_on: object = None,
    storage_location: str = "",
    due_return_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=60).upper()
    kind, description = helpers.choice_note(
        kind, "kind", DOCUMENT_KINDS, description, note_field="description"
    )
    received = validation.require_not_future(
        validation.parse_date(received_on, "received_on")
        if received_on is not None
        else date.today(),
        "received_on",
    )
    storage_location = validation.require_text(storage_location, "storage_location", max_len=200)
    due = (
        validation.parse_date(due_return_on, "due_return_on") if due_return_on is not None else None
    )
    helpers.require_order(due, received, "due_return_on cannot be before received_on")
    note = validation.optional_text(note, "note")
    if matter_id is None and person_id is None:
        raise ValidationError("an original must link to a matter or a person")
    with store.write() as conn:
        helpers.active_staff(conn, received_by_staff_id)
        helpers.check_ref(conn, "matters", matter_id)
        helpers.check_ref(conn, "persons", person_id)
        if conn.execute(
            "SELECT id FROM original_documents WHERE reference = ?", (reference,)
        ).fetchone():
            raise RuleError(f"original document {reference} already exists")
        document_id = helpers.insert_fields(
            conn,
            "original_documents",
            reference=reference,
            matter_id=matter_id,
            person_id=person_id,
            kind=kind,
            description=description,
            received_on=received.isoformat(),
            received_by_staff_id=received_by_staff_id,
            storage_location=storage_location,
            due_return_on=iso_or_none(due),
            note=note,
        )
        _event(
            conn,
            actor,
            document_id=document_id,
            kind="received",
            staff_id=received_by_staff_id,
            day=received,
            location=storage_location,
        )
        helpers.audit(conn, actor, "originals.register", "original_documents", document_id, kind)
        return document_detail(conn, document_id, as_of=received)


def move_document(
    store: Store,
    actor: str,
    document_id: int,
    *,
    staff_id: int,
    storage_location: str,
    on: object = None,
    note: str = "",
) -> Record:
    actor, storage_location = helpers.actor_text(actor, storage_location, "storage_location", 200)
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    with store.write() as conn:
        document = helpers.get_row(conn, "original_documents", document_id)
        helpers.require_status(
            document,
            "held",
            StateError,
            f"document {document_id} is {document['status']}; cannot move",
        )
        helpers.active_staff(conn, staff_id)
        if storage_location == str(document["storage_location"]):
            raise RuleError("the document is already stored there")
        helpers.update_fields(
            conn, "original_documents", document_id, storage_location=storage_location
        )
        _event(
            conn,
            actor,
            document_id=document_id,
            kind="moved",
            staff_id=staff_id,
            day=day,
            location=storage_location,
            note=note,
        )
        return document_detail(conn, document_id, as_of=day)


def return_document(
    store: Store,
    actor: str,
    document_id: int,
    *,
    staff_id: int,
    returned_to: str,
    identity_checked: bool = False,
    on: object = None,
    note: str = "",
) -> Record:
    actor, returned_to = helpers.actor_text(actor, returned_to, "returned_to")
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    if not identity_checked:
        raise ValidationError("returning an original requires a recorded identity check")
    with store.write() as conn:
        document = helpers.get_row(conn, "original_documents", document_id)
        helpers.require_status(
            document,
            "held",
            StateError,
            f"document {document_id} is {document['status']}; cannot return",
        )
        helpers.active_staff(conn, staff_id)
        helpers.require_order(
            day,
            date.fromisoformat(str(document["received_on"])),
            "return date cannot be before the received date",
        )
        conn.execute(
            "UPDATE original_documents SET status = 'returned', returned_on = ?,"
            " returned_to = ?, note = ?, updated_at = ? WHERE id = ?",
            (
                day.isoformat(),
                returned_to,
                note or str(document["note"]),
                helpers.now_iso(),
                document_id,
            ),
        )
        _event(
            conn,
            actor,
            document_id=document_id,
            kind="returned",
            staff_id=staff_id,
            day=day,
            identity_checked=True,
            note=note,
        )
        return document_detail(conn, document_id, as_of=day)


def report_lost(
    store: Store, actor: str, document_id: int, *, staff_id: int, note: str, on: object = None
) -> Record:
    actor, note = helpers.actor_text(actor, note, "note")
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        document = helpers.get_row(conn, "original_documents", document_id)
        helpers.require_status(
            document,
            "held",
            StateError,
            f"document {document_id} is {document['status']}; cannot lose",
        )
        staff = helpers.active_staff(conn, staff_id)
        if staff["role"] not in ("supervisor", "coordinator"):
            raise RuleError("reporting an original lost needs a supervisor or coordinator")
        helpers.update_fields(conn, "original_documents", document_id, status="lost")
        _event(
            conn, actor, document_id=document_id, kind="lost", staff_id=staff_id, day=day, note=note
        )
        return document_detail(conn, document_id, as_of=day)


def report_found(
    store: Store,
    actor: str,
    document_id: int,
    *,
    staff_id: int,
    storage_location: str,
    on: object = None,
    note: str = "",
) -> Record:
    actor, storage_location = helpers.actor_text(actor, storage_location, "storage_location", 200)
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    with store.write() as conn:
        document = helpers.get_row(conn, "original_documents", document_id)
        helpers.require_status(
            document,
            "lost",
            StateError,
            f"document {document_id} is {document['status']}; not lost",
        )
        helpers.active_staff(conn, staff_id)
        helpers.update_fields(
            conn,
            "original_documents",
            document_id,
            status="held",
            storage_location=storage_location,
        )
        _event(
            conn,
            actor,
            document_id=document_id,
            kind="found",
            staff_id=staff_id,
            day=day,
            location=storage_location,
            note=note,
        )
        return document_detail(conn, document_id, as_of=day)


list_documents = listing.detail_lister(
    "original_documents|received_on, reference|status:str? matter_id:int? person_id:int? "
    "as_of:object",
    document_detail,
    ("choice:status;day;parent:matter_id:matters;parent:person_id:persons", DOCUMENT_STATUSES),
)


def _originals_report_body(store: Store, day: date) -> Record:
    documents = list_documents(store, as_of=day)
    # Report entries omit description, storage location and returned-to.
    entries = helpers.project_all(
        documents,
        "document_id=id reference kind status matter_id person_id received_on "
        "due_return_on days_held overdue_return days_overdue",
    )
    held = [e for e in entries if e["status"] == "held"]
    by_kind = helpers.group_entries(held, "kind")
    return {
        "as_of": day.isoformat(),
        "documents": entries,
        "held_by_kind": by_kind,
        "overdue_returns": [e for e in entries if e["overdue_return"]],
        "lost": [e for e in entries if e["status"] == "lost"],
        "long_held": [e for e in held if e["days_held"] is not None and int(e["days_held"]) > 90],
        "totals": {
            "documents": len(entries),
            "held": len(held),
            "returned": sum(1 for e in entries if e["status"] == "returned"),
            "lost": sum(1 for e in entries if e["status"] == "lost"),
            "overdue_returns": sum(1 for e in entries if e["overdue_return"]),
            "long_held": sum(
                1 for e in held if e["days_held"] is not None and int(e["days_held"]) > 90
            ),
        },
    }


originals_report = listing.report_maker(_originals_report_body)
