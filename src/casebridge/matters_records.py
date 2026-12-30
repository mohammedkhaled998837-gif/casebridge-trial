"""Matter deadlines, documents and outcomes.

Split from matters at the file-size seam; matters re-exports these
names so existing imports keep working.
"""

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .listing_declared import ListFilter
from .store import Store

# --- deadlines -------------------------------------------------------


def add_deadline(
    store: Store,
    actor: str,
    *,
    matter_id: int,
    title: str,
    kind: str,
    due_on: object,
    owner_id: int | None = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    kind, due = helpers.choice_date(kind, "kind", validation.DEADLINE_KINDS, due_on, "due_on")
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if due.isoformat() < str(matter["opened_on"]):
            raise RuleError(
                f"due_on {due} is before the matter opened {matter['opened_on']}; check the date"
            )
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed; cannot add deadlines")
        if owner_id is not None:
            owner = helpers.get_row(conn, "staff", owner_id)
            helpers.require_active(owner, "staff", owner_id)
        deadline_id = helpers.insert_created(
            conn,
            "deadlines",
            matter_id=matter_id,
            title=title,
            kind=kind,
            due_on=due,
            owner_id=owner_id,
        )
        return audit_row(
            conn,
            actor,
            "deadline.add",
            "deadlines",
            deadline_id,
            f"matter={matter_id} due={due.isoformat()}",
        )


DEADLINE_STATUSES = ("pending", "done", "missed", "waived")


def list_deadlines(
    store: Store,
    *,
    matter_id: int | None = None,
    status: str | None = None,
    due_before: object = None,
) -> list[entries.Record]:
    """Deadlines; due_before is strict (<), bogus filters refused."""
    filters: list[ListFilter] = []
    if matter_id is not None:
        helpers.get_row(store.conn, "matters", matter_id)
        filters.append(("eq", "d.matter_id", matter_id))
    if status is not None:
        validation.require_choice(status, "status", DEADLINE_STATUSES)
        filters.append(("eq", "d.status", status))
    if due_before is not None:
        filters.append(("clause_date", "d.due_on < ?", due_before, "due_before"))
    return listing.row_list(
        store,
        "deadlines d JOIN matters m ON m.id = d.matter_id|d.due_on, d.id",
        "d.*, m.title AS matter_title",
        tuple(filters),
    )


def resolve_deadline(
    store: Store, actor: str, deadline_id: int, *, outcome: str, on: object, note: str = ""
) -> entries.Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", ("done", "missed", "waived"))
    when, note = helpers.date_note(on, "on", note, "note")
    if outcome in ("missed", "waived") and not note:
        raise RuleError(f"a {outcome} deadline requires a note explaining why")
    with store.write() as conn:
        deadline = helpers.get_row(conn, "deadlines", deadline_id)
        if deadline["status"] != "pending":
            raise StateError(f"deadline {deadline_id} is already {deadline['status']}")
        conn.execute(
            "UPDATE deadlines SET status = ?, completed_on = ?, note = ? WHERE id = ?",
            (outcome, when.isoformat(), note, deadline_id),
        )
        helpers.audit(conn, actor, "deadline.resolve", "deadlines", deadline_id, outcome)
        result = helpers.row_dict(helpers.get_row(conn, "deadlines", deadline_id))
        # Recurring rules chain: resolving an occurrence spawns the next
        # on cadence (no-op for one-off deadlines, paused/ended rules,
        # closed matters, or exhausted limits).
        from .recurrence import spawn_next_after_resolution

        result["next_occurrence"] = spawn_next_after_resolution(conn, actor, deadline)
        return result


# --- documents -------------------------------------------------------


def add_document(
    store: Store, actor: str, *, matter_id: int, name: str, required: bool = True
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed; cannot add documents")
        existing = conn.execute(
            "SELECT id FROM documents WHERE matter_id = ? AND lower(name) = lower(?)",
            (matter_id, name),
        ).fetchone()
        if existing:
            raise RuleError(f"document '{name}' is already on matter {matter_id}'s checklist")
        doc_id = helpers.insert_created(
            conn,
            "documents",
            matter_id=matter_id,
            name=name,
            required=1 if required else 0,
            status="needed",
        )
        return audit_row(conn, actor, "document.add", "documents", doc_id, name)


list_documents = listing.row_lister(
    "documents|id|+matter_id:int!", "*", "parent_only:matters:matter_id;eq:matter_id"
)


def receive_document(
    store: Store, actor: str, document_id: int, *, received_on: object
) -> entries.Record:
    actor, received = helpers.actor_date(actor, received_on, "received_on")
    with store.write() as conn:
        doc = helpers.get_row(conn, "documents", document_id)
        if doc["status"] != "needed":
            raise StateError(f"document {document_id} is {doc['status']}; cannot receive")
        conn.execute(
            "UPDATE documents SET status = 'received', received_on = ? WHERE id = ?",
            (received.isoformat(), document_id),
        )
        return audit_row(conn, actor, "document.receive", "documents", document_id)


def verify_document(
    store: Store, actor: str, document_id: int, *, verified_by: int
) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        doc = helpers.get_row(conn, "documents", document_id)
        if doc["status"] != "received":
            raise StateError(
                f"document {document_id} is {doc['status']}; only received documents verify"
            )
        verifier = helpers.get_row(conn, "staff", verified_by)
        helpers.require_active(verifier, "staff", verified_by)
        conn.execute(
            "UPDATE documents SET status = 'verified', verified_by = ? WHERE id = ?",
            (verified_by, document_id),
        )
        return audit_row(
            conn, actor, "document.verify", "documents", document_id, f"by staff {verified_by}"
        )


def waive_document(
    store: Store, actor: str, document_id: int, *, reason: str, not_applicable: bool = False
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    target = "not_applicable" if not_applicable else "waived"
    with store.write() as conn:
        doc = helpers.get_row(conn, "documents", document_id)
        if doc["status"] in ("verified", "waived", "not_applicable"):
            raise StateError(f"document {document_id} is already {doc['status']}")
        conn.execute(
            "UPDATE documents SET status = ?, waive_reason = ? WHERE id = ?",
            (target, reason, document_id),
        )
        return audit_row(conn, actor, f"document.{target}", "documents", document_id, reason)


def update_deadline(
    store: Store,
    actor: str,
    deadline_id: int,
    *,
    title: str = "",
    due_on: object = None,
    owner_id: int | None = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        deadline = helpers.get_row(conn, "deadlines", deadline_id)
        if deadline["status"] != "pending":
            raise StateError(f"deadline {deadline_id} is {deadline['status']}; only pending edit")
        matter = helpers.get_row(conn, "matters", deadline["matter_id"])
        due = deadline["due_on"]
        if due_on:
            due_date = validation.parse_date(due_on, "due_on")
            if due_date.isoformat() < str(matter["opened_on"]):
                raise RuleError(
                    f"due_on {due_date} is before the matter opened {matter['opened_on']}"
                )
            due = due_date.isoformat()
        if owner_id is not None:
            owner = helpers.get_row(conn, "staff", owner_id)
            helpers.require_active(owner, "staff", owner_id)
        conn.execute(
            "UPDATE deadlines SET title = ?, due_on = ?, owner_id = ? WHERE id = ?",
            (
                validation.require_text(title, "title")
                if str(title).strip()
                else deadline["title"],
                due,
                owner_id if owner_id is not None else deadline["owner_id"],
                deadline_id,
            ),
        )
        return audit_row(conn, actor, "deadline.update", "deadlines", deadline_id, str(due))


def correct_document(
    store: Store,
    actor: str,
    document_id: int,
    *,
    action: str,
    received_on: object = None,
    verified_by: int | None = None,
) -> entries.Record:
    """Fix received date/verifier, or un-verify/un-receive a document."""
    actor = helpers.require_actor(actor)
    action = validation.require_choice(action, "action", ("correct", "unverify", "unreceive"))
    with store.write() as conn:
        doc = helpers.get_row(conn, "documents", document_id)
        if action == "unverify":
            if doc["status"] != "verified":
                raise StateError(f"document {document_id} is {doc['status']}; not verified")
            conn.execute(
                "UPDATE documents SET status = 'received', verified_by = NULL WHERE id = ?",
                (document_id,),
            )
        elif action == "unreceive":
            if doc["status"] not in ("received", "verified"):
                raise StateError(f"document {document_id} is {doc['status']}; not received")
            conn.execute(
                "UPDATE documents SET status = 'needed', received_on = NULL,"
                " verified_by = NULL WHERE id = ?",
                (document_id,),
            )
        else:
            if doc["status"] not in ("received", "verified"):
                raise StateError(f"document {document_id} is {doc['status']}; receive it first")
            received = doc["received_on"]
            if received_on:
                received = validation.parse_date(received_on, "received_on").isoformat()
            verifier = doc["verified_by"]
            status = doc["status"]
            if verified_by is not None:
                staff = helpers.get_row(conn, "staff", verified_by)
                helpers.require_active(staff, "staff", verified_by)
                verifier, status = verified_by, "verified"
            conn.execute(
                "UPDATE documents SET received_on = ?, verified_by = ?, status = ? WHERE id = ?",
                (received, verifier, status, document_id),
            )
        return audit_row(conn, actor, f"document.{action}", "documents", document_id)
