"""Reasonable adjustments register for clients and staff.

Operations only. An adjustment records what the clinic agreed to do
differently so a client or staff member can use the service — large
print, a ground-floor room, extra time, a support person present —
and when that agreement is reviewed. Exactly one subject is named,
a person or a staff member, never both. Reviews record continue,
change or end; ending an adjustment closes it with a date, and a
review past its date is surfaced rather than silently lapsing. The
detail of an adjustment can reveal health information, so it never
exports as a CSV register, never appears in report entries and
never enters audit details.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .errors import StateError, ValidationError
from .store import Store

ADJUSTMENT_KINDS = tuple(
    "communication physical_access appointment document_format support_person other".split()
)
ADJUSTMENT_STATUSES = ("requested", "agreed", "declined", "ended")
REVIEW_OUTCOMES = ("continue", "change", "end")


def _adjustment_flags(
    conn: entries.Conn, adjustment: entries.Record, day: date, adjustment_id: int
) -> None:
    adjustment["subject_kind"] = "person" if adjustment["person_id"] is not None else "staff"
    adjustment["review_overdue"] = bool(
        adjustment["status"] == "agreed"
        and adjustment["review_on"]
        and str(adjustment["review_on"]) < day.isoformat()
    )
    reviews = helpers.child_count(conn, "adjustment_reviews|adjustment_id", adjustment_id)
    adjustment["reviews"] = int(reviews)


adjustment_detail = listing.detail_maker(
    "access_adjustments", _adjustment_flags, id_name="adjustment_id"
)


def add_adjustment(
    store: Store,
    actor: str,
    *,
    kind: str,
    detail: str,
    requested_on: object = None,
    person_id: int | None = None,
    staff_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", ADJUSTMENT_KINDS)
    detail = validation.require_text(detail, "detail", max_len=1000)
    requested = validation.require_not_future(
        validation.parse_date(requested_on, "requested_on") if requested_on else date.today(),
        "requested_on",
    )
    if (person_id is None) == (staff_id is None):
        raise ValidationError("name exactly one subject: a person or a staff member")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "persons", person_id)
        helpers.check_ref(conn, "staff", staff_id)
        adjustment_id = helpers.insert_audited(
            conn,
            actor,
            "access_adjustments",
            "adjustment.add",
            person_id=person_id,
            staff_id=staff_id,
            kind=kind,
            detail=detail,
            requested_on=requested.isoformat(),
            note=note,
            audit_detail=kind,
        )
        return adjustment_detail(conn, adjustment_id, as_of=requested)


def decide_adjustment(
    store: Store,
    actor: str,
    adjustment_id: int,
    *,
    outcome: str,
    review_on: object = None,
    on: object = None,
    note: str = "",
) -> entries.Record:
    """Agree (with a review date) or decline a requested adjustment."""
    actor, outcome, day, note = helpers.transition_inputs(
        actor, outcome, ("agreed", "declined"), on, note, "outcome/on/note"
    )
    validation.require_not_future(day, "on")
    review = None
    if outcome == "agreed":
        if review_on is None:
            raise ValidationError("an agreed adjustment needs a review date")
        review = validation.parse_date(review_on, "review_on")
        helpers.require_order(
            review, day, "review_on must be after the agreement date", strict=True
        )
    elif not note:
        raise ValidationError("declining an adjustment requires a note")
    with store.write() as conn:
        adjustment = helpers.get_row(conn, "access_adjustments", adjustment_id)
        if adjustment["status"] != "requested":
            raise StateError(f"adjustment {adjustment_id} is {adjustment['status']}")
        helpers.require_order(
            day, adjustment["requested_on"], "decision date cannot be before requested_on"
        )
        helpers.update_audited(
            conn,
            actor,
            "access_adjustments",
            adjustment_id,
            "adjustment.decide",
            status=outcome,
            agreed_on=day.isoformat() if outcome == "agreed" else None,
            review_on=entries.iso_or_none(review),
            note=helpers.or_stored(note, adjustment, "note"),
            audit_detail=outcome,
        )
        return adjustment_detail(conn, adjustment_id, as_of=day)


def review_adjustment(
    store: Store,
    actor: str,
    adjustment_id: int,
    *,
    reviewed_by_staff_id: int,
    outcome: str,
    next_review_on: object = None,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor, outcome, day, note = helpers.transition_inputs(
        actor, outcome, REVIEW_OUTCOMES, on, note, "outcome/on/note"
    )
    validation.require_not_future(day, "on")
    next_review = None
    if outcome in ("continue", "change"):
        if next_review_on is None:
            raise ValidationError(f"a '{outcome}' review needs the next review date")
        next_review = validation.parse_date(next_review_on, "next_review_on")
        helpers.require_order(
            next_review, day, "next_review_on must be after the review date", strict=True
        )
    with store.write() as conn:
        adjustment = helpers.get_row(conn, "access_adjustments", adjustment_id)
        if adjustment["status"] != "agreed":
            raise StateError(f"adjustment {adjustment_id} is {adjustment['status']}")
        helpers.active_staff(conn, reviewed_by_staff_id)
        review_id = helpers.insert_fields(
            conn,
            "adjustment_reviews",
            adjustment_id=adjustment_id,
            reviewed_by_staff_id=reviewed_by_staff_id,
            reviewed_on=day.isoformat(),
            outcome=outcome,
            next_review_on=entries.iso_or_none(next_review),
            note=note,
        )
        if outcome == "end":
            helpers.update_fields(
                conn,
                "access_adjustments",
                adjustment_id,
                status="ended",
                ended_on=day.isoformat(),
                review_on=None,
            )
        else:
            helpers.update_fields(
                conn,
                "access_adjustments",
                adjustment_id,
                review_on=entries.iso_or_none(next_review),
            )
        helpers.audit(conn, actor, "adjustment.review", "adjustment_reviews", review_id, outcome)
        return adjustment_detail(conn, adjustment_id, as_of=day)


def end_adjustment(
    store: Store, actor: str, adjustment_id: int, *, on: object = None, note: str = ""
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if not note:
        raise ValidationError("ending an adjustment requires a note")
    with store.write() as conn:
        adjustment = helpers.get_row(conn, "access_adjustments", adjustment_id)
        if adjustment["status"] not in ("requested", "agreed"):
            raise StateError(f"adjustment {adjustment_id} is {adjustment['status']}")
        helpers.update_fields(
            conn,
            "access_adjustments",
            adjustment_id,
            status="ended",
            ended_on=day.isoformat(),
            review_on=None,
            note=note,
        )
        helpers.audit(conn, actor, "adjustment.end", "access_adjustments", adjustment_id, "")
        return adjustment_detail(conn, adjustment_id, as_of=day)


list_adjustments = listing.detail_lister(
    "access_adjustments|requested_on, id|status:str? person_id:int? staff_id:int? as_of:object",
    adjustment_detail,
    ("choice:status;day;parent:person_id:persons;parent:staff_id:staff", ADJUSTMENT_STATUSES),
)


list_reviews = listing.row_lister(
    "adjustment_reviews|reviewed_on, id|adjustment_id:int!",
    "*",
    "parent_only:access_adjustments:adjustment_id;eq:adjustment_id",
)


def _adjustments_report_body(store: Store, day: date) -> entries.Record:
    adjustments = list_adjustments(store, as_of=day)
    # Report entries omit adjustment detail and notes.
    rows = helpers.project_all(
        adjustments,
        "adjustment_id=id subject_kind kind status requested_on review_on review_overdue reviews",
    )
    by_kind = helpers.group_entries(adjustments, "kind", where=("status", "agreed"))
    return {
        "as_of": day.isoformat(),
        "adjustments": rows,
        "awaiting_decision": helpers.matching(rows, "status", "requested"),
        "review_overdue": helpers.select(rows, "review_overdue"),
        "agreed_by_kind": by_kind,
        "totals": {
            "adjustments": len(rows),
            **helpers.field_totals(rows, "status", "requested agreed declined ended"),
            "review_overdue": helpers.count(rows, "review_overdue"),
            "for_persons": helpers.count(rows, "subject_kind=person"),
            "for_staff": helpers.count(rows, "subject_kind=staff"),
        },
    }


adjustments_report = listing.report_maker(_adjustments_report_body)


def update_detail(
    store: Store, actor: str, adjustment_id: int, *, detail: str, note: str = ""
) -> entries.Record:
    """Replace the agreed detail after a change review; detail stays private."""
    actor, detail = helpers.actor_text(actor, detail, "detail", 1000)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        adjustment = helpers.get_row(conn, "access_adjustments", adjustment_id)
        if adjustment["status"] not in ("requested", "agreed"):
            raise StateError(f"adjustment {adjustment_id} is {adjustment['status']}")
        helpers.update_audited(
            conn,
            actor,
            "access_adjustments",
            adjustment_id,
            "adjustment.detail_update",
            detail=detail,
            note=helpers.or_stored(note, adjustment, "note"),
        )
        return adjustment_detail(conn, adjustment_id)
