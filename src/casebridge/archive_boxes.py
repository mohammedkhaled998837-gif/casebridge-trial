"""Off-site archive boxes and retrieval requests.

Operations only. Closed files are sealed in boxes described by
contents class and file count, never by client name, and held by an
archive supplier until their retention review date. A box can be
retrieved (requested, received, returned) one open retrieval at a
time; while it is out its status says so. Destruction is recorded
only once the retention review date has passed, no legal hold is
flagged and no retrieval is open, with the supplier's destruction
reference kept private. Box locations and destruction references
never export as a CSV register and never enter audit details.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

BOX_STATUSES = ("stored", "retrieved", "destroyed")
CONTENTS_CLASSES = ("closed_matters", "finance", "governance", "personnel", "other")
RETRIEVAL_STATUSES = ("requested", "received", "returned", "cancelled")
OPEN_RETRIEVAL = ("requested", "received")


def _box_flags(conn: entries.Conn, box: entries.Record, day: date, box_id: int) -> None:
    box.update(
        legal_hold=bool(box["legal_hold"]),
        review_due=bool(
            box["status"] != "destroyed" and str(box["retention_review_on"]) <= day.isoformat()
        ),
    )
    open_row = helpers.first_row(
        conn,
        "SELECT * FROM archive_retrievals WHERE box_id = ? AND status IN ('requested',"
        " 'received') ORDER BY id LIMIT 1",
        (box_id,),
    )
    box.update(
        open_retrieval={
            "retrieval_id": int(open_row["id"]),
            "status": str(open_row["status"]),
            "due_back_on": str(open_row["due_back_on"]),
            "overdue_return": bool(
                open_row["status"] == "received"
                and helpers.before_day(open_row, "due_back_on", day)
            ),
        }
        if open_row is not None
        else None,
        destruction_eligible=bool(
            box["status"] == "stored" and box["review_due"] and not box["legal_hold"]
        ),
    )


box_detail = listing.detail_maker("archive_boxes", _box_flags, id_name="box_id")


def add_box(
    store: Store,
    actor: str,
    *,
    code: str,
    sealed_on: object,
    retention_review_on: object,
    contents_class: str = "closed_matters",
    file_count: int = 0,
    supplier_id: int | None = None,
    legal_hold: bool = False,
    location_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    contents_class, file_count = helpers.choice_int(
        contents_class, "contents_class", CONTENTS_CLASSES, file_count, "file_count", 0, 100_000
    )
    sealed = validation.require_not_future(
        validation.parse_date(sealed_on, "sealed_on"), "sealed_on"
    )
    review = validation.parse_date(retention_review_on, "retention_review_on")
    if review <= sealed:
        raise ValidationError("retention_review_on must be after sealed_on")
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=200)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "suppliers", supplier_id)
        if helpers.first_row(conn, "SELECT id FROM archive_boxes WHERE code = ?", (code,)):
            raise RuleError(f"archive box {code} already exists")
        box_id = helpers.insert_audited(
            conn,
            actor,
            "archive_boxes",
            "archive.box_add",
            code=code,
            supplier_id=supplier_id,
            contents_class=contents_class,
            file_count=file_count,
            sealed_on=sealed,
            retention_review_on=review,
            legal_hold=1 if legal_hold else 0,
            location_detail=location_detail,
            note=note,
            audit_detail=code,
        )
        return box_detail(conn, box_id)


def set_legal_hold(
    store: Store, actor: str, box_id: int, *, legal_hold: bool, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        box = helpers.get_row(conn, "archive_boxes", box_id)
        if box["status"] == "destroyed":
            raise StateError(f"archive box {box_id} is destroyed")
        helpers.update_audited(
            conn,
            actor,
            "archive_boxes",
            box_id,
            "archive.legal_hold",
            legal_hold=1 if legal_hold else 0,
            note=helpers.or_stored(note, box, "note"),
            audit_detail="hold" if legal_hold else "released",
        )
        return box_detail(conn, box_id)


def destroy_box(
    store: Store,
    actor: str,
    box_id: int,
    *,
    destruction_ref: str,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor, destruction_ref = helpers.actor_text(actor, destruction_ref, "destruction_ref", 120)
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    with store.write() as conn:
        box = box_detail(conn, box_id, as_of=day)
        if box["status"] == "destroyed":
            raise StateError(f"archive box {box_id} is already destroyed")
        if box["status"] != "stored":
            raise RuleError(f"box {box['code']} is out on retrieval; return it first")
        if box["legal_hold"]:
            raise RuleError(f"box {box['code']} is under legal hold and cannot be destroyed")
        if not box["review_due"]:
            raise RuleError(
                f"box {box['code']} retention review is {box['retention_review_on']};"
                " destruction is not yet eligible"
            )
        helpers.update_fields(
            conn,
            "archive_boxes",
            box_id,
            status="destroyed",
            destroyed_on=day,
            destruction_ref=destruction_ref,
            note=helpers.or_stored(note, box, "note"),
        )
        helpers.audit(conn, actor, "archive.box_destroy", "archive_boxes", box_id, "")
        return box_detail(conn, box_id, as_of=day)


def _retrieval_flags(
    conn: entries.Conn, retrieval: entries.Record, day: date, retrieval_id: int
) -> None:
    helpers.parent_fields(conn, retrieval, "archive_boxes", "box_id", "code>box_code")
    retrieval["overdue_return"] = bool(
        retrieval["status"] == "received" and helpers.before_day(retrieval, "due_back_on", day)
    )


retrieval_detail = listing.detail_maker(
    "archive_retrievals", _retrieval_flags, id_name="retrieval_id"
)


def request_retrieval(
    store: Store,
    actor: str,
    *,
    box_id: int,
    requested_by_staff_id: int,
    due_back_on: object,
    requested_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    requested = validation.require_not_future(
        validation.parse_date(requested_on, "requested_on") if requested_on else date.today(),
        "requested_on",
    )
    due_back = validation.parse_date(due_back_on, "due_back_on")
    if due_back < requested:
        raise ValidationError("due_back_on cannot be before requested_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        box = box_detail(conn, box_id, as_of=requested)
        if box["status"] != "stored":
            raise StateError(f"archive box {box_id} is {box['status']}")
        if box["open_retrieval"] is not None:
            raise RuleError(f"box {box['code']} already has an open retrieval")
        helpers.active_staff(conn, requested_by_staff_id)
        retrieval_id = helpers.insert_audited(
            conn,
            actor,
            "archive_retrievals",
            "archive.retrieval_request",
            box_id=box_id,
            requested_by_staff_id=requested_by_staff_id,
            requested_on=requested,
            due_back_on=due_back,
            note=note,
        )
        return retrieval_detail(conn, retrieval_id, as_of=requested)


def record_retrieval(
    store: Store, actor: str, retrieval_id: int, *, outcome: str, on: object = None, note: str = ""
) -> entries.Record:
    """Record a retrieval received, returned or cancelled."""
    actor, outcome, day, note = helpers.transition_inputs(
        actor, outcome, ("received", "returned", "cancelled"), on, note, "outcome/on/note"
    )
    validation.require_not_future(day, "on")
    if outcome == "cancelled" and not note:
        raise ValidationError("cancelling a retrieval requires a note")
    with store.write() as conn:
        retrieval = helpers.get_row(conn, "archive_retrievals", retrieval_id)
        status = str(retrieval["status"])
        allowed = {
            "received": ("requested",),
            "returned": ("received",),
            "cancelled": ("requested",),
        }[outcome]
        if status not in allowed:
            raise StateError(f"archive retrieval {retrieval_id} is {status}")
        box_id = int(retrieval["box_id"])
        if outcome == "received":
            helpers.update_fields(
                conn,
                "archive_retrievals",
                retrieval_id,
                status="received",
                received_on=day,
                note=helpers.or_stored(note, retrieval, "note"),
            )
            helpers.update_fields(conn, "archive_boxes", box_id, status="retrieved")
        elif outcome == "returned":
            helpers.update_fields(
                conn,
                "archive_retrievals",
                retrieval_id,
                status="returned",
                returned_on=day,
                note=helpers.or_stored(note, retrieval, "note"),
            )
            helpers.update_fields(conn, "archive_boxes", box_id, status="stored")
        else:
            helpers.update_fields(
                conn, "archive_retrievals", retrieval_id, status="cancelled", note=note
            )
        helpers.audit(
            conn, actor, "archive.retrieval_record", "archive_retrievals", retrieval_id, outcome
        )
        return retrieval_detail(conn, retrieval_id, as_of=day)


list_boxes = listing.detail_lister(
    "archive_boxes|retention_review_on, id|status:str? as_of:object",
    box_detail,
    ("choice:status;day", BOX_STATUSES),
)


list_retrievals = listing.detail_lister(
    "archive_retrievals|requested_on, id|status:str? box_id:int? as_of:object",
    retrieval_detail,
    ("choice:status;day;parent:box_id:archive_boxes", RETRIEVAL_STATUSES),
)


def _archive_report_body(store: Store, day: date) -> entries.Record:
    boxes = list_boxes(store, as_of=day)
    retrievals = list_retrievals(store, as_of=day)
    # Report entries omit box locations and destruction references.
    rows = helpers.project_all(
        boxes,
        "box_id=id code contents_class file_count status retention_review_on legal_hold "
        "review_due destruction_eligible open_retrieval",
    )
    overdue = helpers.flagged(retrievals, "overdue_return")
    return helpers.report_dict(
        day,
        boxes=rows,
        review_due=helpers.flagged(rows, "review_due"),
        destruction_eligible=helpers.flagged(rows, "destruction_eligible"),
        overdue_returns=[
            {"retrieval_id": r["id"], "box_code": r["box_code"], "due_back_on": r["due_back_on"]}
            for r in overdue
        ],
        totals={
            "boxes": len(rows),
            **helpers.field_totals(rows, "status", "stored retrieved destroyed"),
            "legal_holds": sum(1 for e in rows if e["legal_hold"]),
            **helpers.flag_totals(rows, "review_due destruction_eligible"),
            "open_retrievals": sum(1 for r in retrievals if r["status"] in OPEN_RETRIEVAL),
            "overdue_returns": len(overdue),
            "files_stored": sum(int(e["file_count"]) for e in rows if e["status"] != "destroyed"),
        },
    )


archive_report = listing.report_maker(_archive_report_body)


def extend_retention(
    store: Store, actor: str, box_id: int, *, retention_review_on: object, note: str
) -> entries.Record:
    """Push a box's retention review later; it can never move earlier."""
    actor, review = helpers.actor_date(actor, retention_review_on, "retention_review_on")
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        box = helpers.get_row(conn, "archive_boxes", box_id)
        if box["status"] == "destroyed":
            raise StateError(f"archive box {box_id} is destroyed")
        if review.isoformat() <= str(box["retention_review_on"]):
            raise ValidationError("retention review can only move later")
        helpers.update_audited(
            conn,
            actor,
            "archive_boxes",
            box_id,
            "archive.retention_extend",
            retention_review_on=review,
            note=note,
            audit_detail=review,
        )
        return box_detail(conn, box_id)
