"""Lone-working safety: planned sessions, check-ins, overdue escalation.

Operations only. When staff work away from the office (home visits,
outreach, court, travel) they record a session with a named buddy,
when they start and when they expect to be back. Check-ins extend the
expected return; completing closes the session. A session past its
expected return with no completion is overdue and stays visible
until the buddy or a supervisor escalates or the staff member checks
in. This is a diary, not live tracking: no location is recorded
beyond the free-text detail staff choose to leave for their buddy,
and that detail never exports as a CSV register, never appears in
report entries, and never enters audit details.
"""

from datetime import datetime, timedelta, timezone

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("home_visit", "outreach", "court", "travel", "evening_session", "other")
STATUSES = ("planned", "active", "completed", "cancelled")
CHECKIN_KINDS = ("start", "check_in", "extend", "complete", "escalate")


def _parse(value: object, field: str) -> datetime:
    return validation.parse_datetime(value, field)


def _happened(at: object) -> datetime:
    """The moment a session step happened; it cannot be tomorrow.

    Starting, checking in, completing, cancelling and escalating are
    steps recorded as already done, so a future ``at`` would clear an
    overdue session from today's board for a step that has not
    happened. Planning a session ahead stays legitimate and never
    passes through here.
    """
    moment = _parse(at, "at") if at is not None else datetime.now(timezone.utc)
    return validation.require_moment_not_future(moment, "at")


def _session_flags(
    conn: entries.Conn, session: entries.Record, moment: datetime, session_id: int
) -> None:
    session["staff_name"] = helpers.row_name(conn, "staff", session["staff_id"])
    session["buddy_name"] = helpers.row_name(conn, "staff", session["buddy_staff_id"])
    checkins = helpers.select_rows(
        conn, "lone_work_checkins WHERE session_id = ? ORDER BY occurred_at, id", (session_id,)
    )
    session["checkins"] = checkins
    session["checkin_count"] = len(checkins)
    expected = datetime.fromisoformat(str(session["expected_back_at"]))
    session["overdue"] = bool(session["status"] in ("planned", "active") and expected < moment)
    session["minutes_overdue"] = (
        int((moment - expected).total_seconds() // 60) if session["overdue"] else 0
    )
    session["escalated"] = session["escalated_at"] is not None


session_detail = listing.detail_maker(
    "lone_work_sessions", _session_flags, id_name="session_id", moment=True
)


def _checkin(
    conn: entries.Conn,
    actor: str,
    *,
    session_id: int,
    staff_id: int,
    kind: str,
    occurred_at: datetime,
    expected_back_at: datetime | None = None,
    note: str = "",
) -> int:
    checkin_id = helpers.insert_audited(
        conn,
        actor,
        "lone_work_checkins",
        "lone_work.checkin",
        "session_id staff_id kind occurred_at expected_back_at note",
        (
            session_id,
            staff_id,
            kind,
            occurred_at.isoformat(),
            entries.iso_or_none(expected_back_at),
            note,
        ),
        audit_detail=kind,
    )
    return checkin_id


def plan_session(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    buddy_staff_id: int,
    kind: str = "outreach",
    location_detail: str = "",
    starts_at: object,
    expected_back_at: object,
    max_session_hours: int,
    note: str = "",
) -> entries.Record:
    max_session_hours = validation.require_int(max_session_hours, "max_session_hours", 1, 168)
    actor, kind = helpers.actor_choice(actor, kind, "kind", KINDS)
    location_detail = validation.require_text(location_detail, "location_detail")
    starts = _parse(starts_at, "starts_at")
    expected = _parse(expected_back_at, "expected_back_at")
    helpers.require_order(expected, starts, "expected_back_at must be after starts_at", strict=True)
    if expected - starts > timedelta(hours=max_session_hours):
        raise ValidationError(
            f"session exceeds the clinic limit max_session_hours={max_session_hours}"
        )
    note = validation.optional_text(note, "note")
    if staff_id == buddy_staff_id:
        raise ValidationError("the buddy cannot be the staff member working alone")
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        helpers.active_staff(conn, buddy_staff_id)
        clash = helpers.overlapping_rows(
            conn.execute(
                "SELECT id, starts_at, expected_back_at FROM lone_work_sessions"
                " WHERE staff_id = ? AND status IN ('planned', 'active')",
                (staff_id,),
            ).fetchall(),
            starts,
            expected,
            end_column="expected_back_at",
        )
        if clash:
            raise RuleError(f"staff {staff_id} already has a lone-working session then")
        session_id = helpers.insert_audited(
            conn,
            actor,
            "lone_work_sessions",
            "lone_work.plan",
            "staff_id buddy_staff_id kind location_detail starts_at expected_back_at note",
            (
                staff_id,
                buddy_staff_id,
                kind,
                location_detail,
                starts.isoformat(),
                expected.isoformat(),
                note,
            ),
            audit_detail=kind,
        )
        return session_detail(conn, session_id, as_of=starts)


def start_session(
    store: Store, actor: str, session_id: int, *, at: object = None, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    moment = _happened(at)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        session = helpers.get_row(conn, "lone_work_sessions", session_id)
        if session["status"] != "planned":
            raise StateError(f"lone-working session {session_id} is {session['status']}")
        helpers.update_fields(conn, "lone_work_sessions", session_id, "status", ("active",))
        _checkin(
            conn,
            actor,
            session_id=session_id,
            staff_id=int(session["staff_id"]),
            kind="start",
            occurred_at=moment,
            note=note,
        )
        return session_detail(conn, session_id, as_of=moment)


def check_in(
    store: Store,
    actor: str,
    session_id: int,
    *,
    at: object = None,
    expected_back_at: object = None,
    max_session_hours: int | None = None,
    note: str = "",
) -> entries.Record:
    """Record a check-in; optionally extend the expected return."""
    actor = helpers.require_actor(actor)
    moment = _happened(at)
    new_expected = _parse(expected_back_at, "expected_back_at") if expected_back_at else None
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        session = helpers.get_row(conn, "lone_work_sessions", session_id)
        if session["status"] not in ("planned", "active"):
            raise StateError(f"lone-working session {session_id} is {session['status']}")
        starts = datetime.fromisoformat(str(session["starts_at"]))
        if new_expected is not None:
            helpers.require_order(
                new_expected,
                moment,
                "extended expected_back_at must be after the check-in",
                strict=True,
            )
            if max_session_hours is None:
                raise ValidationError(
                    "extending requires max_session_hours, the clinic's own longest session"
                )
            limit = validation.require_int(max_session_hours, "max_session_hours", 1, 168)
            if new_expected - starts > timedelta(hours=limit):
                raise ValidationError(f"session exceeds the clinic limit max_session_hours={limit}")
            helpers.update_fields(
                conn,
                "lone_work_sessions",
                session_id,
                "expected_back_at status",
                (new_expected.isoformat(), "active"),
            )
        elif session["status"] == "planned":
            helpers.update_fields(conn, "lone_work_sessions", session_id, "status", ("active",))
        _checkin(
            conn,
            actor,
            session_id=session_id,
            staff_id=int(session["staff_id"]),
            kind="extend" if new_expected else "check_in",
            occurred_at=moment,
            expected_back_at=new_expected,
            note=note,
        )
        return session_detail(conn, session_id, as_of=moment)


def complete_session(
    store: Store, actor: str, session_id: int, *, at: object = None, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    moment = _happened(at)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        session = helpers.get_row(conn, "lone_work_sessions", session_id)
        if session["status"] not in ("planned", "active"):
            raise StateError(f"lone-working session {session_id} is {session['status']}")
        helpers.require_order(
            moment,
            datetime.fromisoformat(str(session["starts_at"])),
            "completion cannot be before the session start",
        )
        helpers.update_fields(
            conn,
            "lone_work_sessions",
            session_id,
            "status completed_at",
            ("completed", moment.isoformat()),
        )
        _checkin(
            conn,
            actor,
            session_id=session_id,
            staff_id=int(session["staff_id"]),
            kind="complete",
            occurred_at=moment,
            note=note,
        )
        return session_detail(conn, session_id, as_of=moment)


def cancel_session(
    store: Store, actor: str, session_id: int, *, reason: str, at: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    moment = _happened(at)
    with store.write() as conn:
        session = helpers.get_row(conn, "lone_work_sessions", session_id)
        if session["status"] != "planned":
            raise StateError(
                f"lone-working session {session_id} is {session['status']};"
                " only a planned session can be cancelled"
            )
        helpers.update_fields(
            conn, "lone_work_sessions", session_id, "status cancel_reason", ("cancelled", reason)
        )
        helpers.audit(conn, actor, "lone_work.cancel", "lone_work_sessions", session_id, "")
        return session_detail(conn, session_id, as_of=moment)


def escalate_session(
    store: Store,
    actor: str,
    session_id: int,
    *,
    by_staff_id: int,
    at: object = None,
    note: str = "",
) -> entries.Record:
    """Buddy or supervisor escalates an overdue session."""
    actor = helpers.require_actor(actor)
    moment = _happened(at)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        session = helpers.get_row(conn, "lone_work_sessions", session_id)
        if session["status"] not in ("planned", "active"):
            raise StateError(f"lone-working session {session_id} is {session['status']}")
        by = helpers.active_staff(conn, by_staff_id)
        if by_staff_id != int(session["buddy_staff_id"]) and by["role"] not in (
            "supervisor",
            "coordinator",
        ):
            raise RuleError("only the named buddy or a supervisor can escalate")
        if by_staff_id == int(session["staff_id"]):
            raise RuleError("the staff member cannot escalate their own session")
        expected = datetime.fromisoformat(str(session["expected_back_at"]))
        if moment <= expected:
            raise RuleError("session is not overdue yet; nothing to escalate")
        if session["escalated_at"] is not None:
            raise StateError(f"lone-working session {session_id} is already escalated")
        helpers.update_fields(
            conn, "lone_work_sessions", session_id, "escalated_at", (moment.isoformat(),)
        )
        _checkin(
            conn,
            actor,
            session_id=session_id,
            staff_id=by_staff_id,
            kind="escalate",
            occurred_at=moment,
            note=note,
        )
        return session_detail(conn, session_id, as_of=moment)


list_sessions = listing.detail_lister(
    "lone_work_sessions|starts_at, id|status:str? staff_id:int? buddy_staff_id:int? as_of:object",
    session_detail,
    ("choice:status;moment;parent:staff_id:staff;parent:buddy_staff_id:staff", STATUSES),
)


def lone_work_report(store: Store, *, as_of: object = None) -> entries.Record:
    moment = _parse(as_of, "as_of") if as_of is not None else datetime.now(timezone.utc)
    sessions = list_sessions(store, as_of=moment)
    # Report entries omit location detail and notes.
    rows = helpers.project_all(
        sessions,
        "session_id=id staff_id staff_name buddy_staff_id kind status starts_at "
        "expected_back_at overdue minutes_overdue escalated checkin_count",
    )
    overdue = [e for e in rows if e["overdue"]]
    return {
        "as_of": moment.isoformat(),
        "sessions": rows,
        "overdue": overdue,
        "overdue_unescalated": [e for e in overdue if not e["escalated"]],
        "active": [e for e in rows if e["status"] == "active"],
        "totals": {
            "sessions": len(rows),
            **helpers.field_totals(rows, "status", "planned active completed cancelled"),
            "overdue": len(overdue),
            "overdue_unescalated": sum(1 for e in overdue if not e["escalated"]),
            "escalated": sum(1 for e in rows if e["escalated"]),
        },
    }
