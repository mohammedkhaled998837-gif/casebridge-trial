"""Governance decisions register and reporting.

Split from governance.py: meetings/attendance live there, the
decisions register (record, implement, defer, list) and the
governance report live here.
"""

from datetime import date
from typing import Any

from . import entries, helpers, listing, validation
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


def list_decisions(
    store: Store, *, status: entries.OptText = None, overdue_as_of: object = None
) -> list[entries.Record]:
    clauses: entries.StrList = []
    params: list[Any] = []
    if status is not None:
        clauses.append("status = ?")
        params.append(validation.require_choice(status, "status", validation.DECISION_STATUSES))
    if overdue_as_of is not None:
        day = validation.parse_date(overdue_as_of, "overdue_as_of")
        clauses.append("status = 'approved' AND due_on IS NOT NULL AND due_on < ?")
        params.append(day.isoformat())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(
        f"SELECT * FROM governance_decisions {where} ORDER BY due_on IS NULL, due_on, id", params
    ).fetchall()
    return helpers.rows_dict(rows)


def _governance_report_body(store: Store, day: date) -> entries.Record:
    conn = store.conn
    members = list_board_members(store, as_of=day)
    meetings_by_status = helpers.group_counts(conn, "status", "governance_meetings")
    decisions_by_status = helpers.group_counts(conn, "status", "governance_decisions")
    upcoming = helpers.select_rows(
        conn,
        "governance_meetings WHERE status = 'scheduled' AND starts_at >= ?"
        " ORDER BY starts_at LIMIT 10",
        (day.isoformat(),),
    )
    minutes_pending = helpers.rows_dict(
        conn.execute(
            "SELECT id, title, starts_at, minutes_status FROM governance_meetings"
            " WHERE status = 'held' AND minutes_status != 'approved' ORDER BY starts_at"
        ).fetchall()
    )
    return helpers.report_dict(
        day,
        active_board_members=len(members),
        terms_expiring_90d=entries.select(members, "term_ends_within_90d"),
        terms_expired=entries.select(members, "term_expired"),
        meetings_by_status=meetings_by_status,
        decisions_by_status=decisions_by_status,
        overdue_decisions=list_decisions(store, overdue_as_of=day),
        upcoming_meetings=upcoming,
        minutes_not_approved=minutes_pending,
    )


governance_report = listing.report_maker(_governance_report_body)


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
