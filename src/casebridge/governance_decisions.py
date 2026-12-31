"""Governance decisions register and reporting.

Split from governance.py: meetings/attendance live there, the
decisions register (record, implement, defer, list) and the
governance report live here.
"""

from datetime import date

from . import entries, helpers, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError, ValidationError
from .governance import list_board_members
from .store import Store


def record_decision(
    store: Store,
    actor: str,
    meeting_id: int,
    *,
    title: str,
    decision: str = "",
    category: str = "operations",
    status: str = "approved",
    owner_staff_id: int | None = None,
    owner_board_member_id: int | None = None,
    due_on: object = None,
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title", 300)
    category = validation.require_choice(category, "category", validation.DECISION_CATEGORIES)
    status = validation.require_choice(status, "status", validation.DECISION_STATUSES)
    if status == "implemented":
        raise ValidationError("record a decision as approved, then mark it implemented")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    if status == "approved" and owner_staff_id is None and owner_board_member_id is None:
        raise RuleError("an approved decision needs an owner (staff or board member)")
    with store.write() as conn:
        meeting = helpers.get_row(conn, "governance_meetings", meeting_id)
        if meeting["status"] != "held":
            raise StateError(
                f"decisions require a held meeting; meeting {meeting_id} is {meeting['status']}"
            )
        helpers.check_ref(conn, "staff", owner_staff_id)
        if owner_board_member_id is not None:
            member = helpers.get_row(conn, "board_members", owner_board_member_id)
            if not member["active"]:
                raise RuleError(f"board member {owner_board_member_id} is retired")
        return helpers.insert_row(
            conn,
            actor,
            "governance_decisions",
            "governance.decision",
            "meeting_id title decision category status owner_staff_id owner_board_member_id due_on",
            (
                meeting_id,
                title,
                validation.optional_text(decision, "decision", max_len=2000),
                category,
                status,
                owner_staff_id,
                owner_board_member_id,
                due if due else None,
            ),
            audit_detail=title,
        )


def implement_decision(
    store: Store, actor: str, decision_id: int, *, implemented_on: object, note: str = ""
) -> entries.Record:
    actor, implemented = helpers.actor_date(actor, implemented_on, "implemented_on")
    validation.require_not_future(implemented, "implemented_on")
    with store.write() as conn:
        helpers.fetch_status(conn, "governance_decisions", decision_id, "approved", "decision")
        helpers.update_fields(
            conn,
            "governance_decisions",
            decision_id,
            "status implemented_on implementation_note",
            ("implemented", implemented, validation.optional_text(note, "note")),
        )
        return audit_row(
            conn, actor, "governance.decision_implemented", "governance_decisions", decision_id
        )


def _present_decision_as_of(
    decision: entries.Record, meeting_starts_at: str, day: date
) -> entries.Record | None:
    """A decision as it stood on ``day``, or ``None`` before its meeting.

    A decision exists from the meeting that recorded it, so one from
    a meeting after the day is absent. One implemented after the day
    was still approved on it, without its later implementation day
    or note. Deferral records no day of its own, so a deferred
    decision keeps its current status and due day rather than
    inventing the day it was deferred.
    """
    if meeting_starts_at[:10] > day.isoformat():
        return None
    presented = dict(decision)
    implemented_on = presented.get("implemented_on")
    if implemented_on and str(implemented_on) > day.isoformat():
        presented["status"] = "approved"
        presented["implemented_on"] = None
        presented["implementation_note"] = ""
    return presented


def list_decisions(
    store: Store, *, status: object = None, overdue_as_of: object = None
) -> list[entries.Record]:
    wanted = (
        validation.require_choice(status, "status", validation.DECISION_STATUSES)
        if status is not None
        else None
    )
    day = (
        validation.parse_date(overdue_as_of, "overdue_as_of") if overdue_as_of is not None else None
    )
    rows = helpers.query_dicts(
        store.conn,
        "SELECT d.*, m.starts_at AS meeting_starts_at FROM governance_decisions d"
        " JOIN governance_meetings m ON m.id = d.meeting_id"
        " ORDER BY d.due_on IS NULL, d.due_on, d.id",
    )
    decisions = []
    for row in rows:
        meeting_starts_at = str(row.pop("meeting_starts_at"))
        presented = _present_decision_as_of(row, meeting_starts_at, day) if day is not None else row
        if presented is None:
            continue
        if wanted is not None and presented["status"] != wanted:
            continue
        if day is not None:
            due_on = presented.get("due_on")
            if not (presented["status"] == "approved" and due_on and str(due_on) < day.isoformat()):
                continue
        decisions.append(presented)
    return decisions


def _present_meeting_as_of(meeting: entries.Record, day: date) -> entries.Record:
    """A meeting as it stood on ``day``.

    A meeting held after the day was still scheduled on it, with its
    minutes still pending. Cancellation and minutes approval record
    no day of their own, so a cancelled meeting and approved minutes
    keep their current standing rather than inventing a day.
    """
    presented = dict(meeting)
    if str(presented["starts_at"])[:10] > day.isoformat() and presented["status"] == "held":
        presented["status"] = "scheduled"
        presented["minutes_status"] = "pending"
    return presented


def _status_counts(rows: list[entries.Record]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[str(row["status"])] = counts.get(str(row["status"]), 0) + 1
    return counts


def _governance_report_body(store: Store, day: date) -> entries.Record:
    conn = store.conn
    members = list_board_members(store, as_of=day)
    meetings = [
        _present_meeting_as_of(row, day)
        for row in helpers.select_rows(conn, "governance_meetings ORDER BY starts_at")
    ]
    decision_rows = helpers.query_dicts(
        conn,
        "SELECT d.*, m.starts_at AS meeting_starts_at FROM governance_decisions d"
        " JOIN governance_meetings m ON m.id = d.meeting_id",
    )
    decisions = []
    for row in decision_rows:
        presented = _present_decision_as_of(row, str(row.pop("meeting_starts_at")), day)
        if presented is not None:
            decisions.append(presented)
    upcoming = [
        meeting
        for meeting in meetings
        if meeting["status"] == "scheduled" and str(meeting["starts_at"]) >= day.isoformat()
    ][:10]
    minutes_pending = [
        {
            "id": meeting["id"],
            "title": meeting["title"],
            "starts_at": meeting["starts_at"],
            "minutes_status": meeting["minutes_status"],
        }
        for meeting in meetings
        if meeting["status"] == "held" and meeting["minutes_status"] != "approved"
    ]
    return helpers.report_dict(
        day,
        active_board_members=len(members),
        terms_expiring_90d=entries.select(members, "term_ends_within_90d"),
        terms_expired=entries.select(members, "term_expired"),
        meetings_by_status=_status_counts(meetings),
        decisions_by_status=_status_counts(decisions),
        overdue_decisions=list_decisions(store, overdue_as_of=day),
        upcoming_meetings=upcoming,
        minutes_not_approved=minutes_pending,
    )


def governance_report(store: Store, *, as_of: object = None) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    return _governance_report_body(store, day)


def defer_decision(
    store: Store, actor: str, decision_id: int, *, due_on: object, note: str = ""
) -> entries.Record:
    """Defer an approved decision to a later implementation date."""
    actor, due = helpers.actor_date(actor, due_on, "due_on")
    with store.write() as conn:
        helpers.fetch_status(conn, "governance_decisions", decision_id, "approved", "decision")
        helpers.update_fields(
            conn,
            "governance_decisions",
            decision_id,
            "status due_on implementation_note",
            ("deferred", due, validation.optional_text(note, "note")),
        )
        return audit_row(
            conn,
            actor,
            "governance.decision_deferred",
            "governance_decisions",
            decision_id,
            due.isoformat(),
        )
