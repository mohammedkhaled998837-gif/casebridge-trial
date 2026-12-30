"""Casework supervision: arrangements, sessions, actions, compliance.

Every casework staff member should have a named supervisor and a
cadence; sessions record that supervision happened (duration,
matters reviewed, wellbeing discussed) without recording case
substance, and actions carry follow-ups to evidence-backed closure.
The report names who is unsupervised, whose supervision is overdue,
and which supervisors carry how many supervisees. Operations only.
"""

from datetime import date, timedelta
from typing import Any

from . import helpers, listing, validation
from .audit_tail import audit_row
from .entries import Record
from .errors import RuleError, StateError
from .store import Store

ARRANGEMENT_STATUSES = validation.ACTIVE_PAUSED_ENDED
SESSION_STATUSES = ("scheduled", "held", "cancelled", "no_show")
ACTION_STATUSES = ("open", "done", "deferred", "dropped")
SUPERVISOR_ROLES = validation.LEAD_ROLES
CASEWORK_ROLES = ("attorney", "paralegal", "intake_worker")


def create_arrangement(
    store: Store,
    actor: str,
    *,
    supervisee_staff_id: object,
    supervisor_staff_id: object,
    cadence_days: object = 30,
    focus: object = "",
    starts_on: object = None,
) -> Record:
    actor, cadence = helpers.actor_int(actor, cadence_days, "cadence_days", 7, 180)
    focus_text = validation.optional_text(focus, "focus", max_len=300)
    start = validation.optional_date(starts_on, "starts_on") or date.today()
    if supervisee_staff_id == supervisor_staff_id:
        raise RuleError("a staff member cannot supervise themselves")
    with store.write() as conn:
        supervisee = helpers.get_row(conn, "staff", supervisee_staff_id)
        supervisor = helpers.get_row(conn, "staff", supervisor_staff_id)
        if not supervisee["active"]:
            raise RuleError("supervisee is not an active staff member")
        if not supervisor["active"]:
            raise RuleError("supervisor is not an active staff member")
        if supervisor["role"] not in SUPERVISOR_ROLES:
            raise RuleError(
                f"supervisor must hold a supervisor/coordinator role, not {supervisor['role']}"
            )
        existing = helpers.first_row(
            conn,
            "SELECT id FROM supervision_arrangements WHERE supervisee_staff_id = ?"
            " AND status = 'active'",
            (supervisee_staff_id,),
        )
        if existing is not None:
            raise RuleError(
                f"staff member already has active supervision arrangement {existing['id']}"
            )
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO supervision_arrangements (supervisee_staff_id, supervisor_staff_id,"
            " cadence_days, focus, starts_on, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                supervisee_staff_id,
                supervisor_staff_id,
                cadence,
                focus_text,
                start.isoformat(),
                now,
                now,
            ),
        )
        arrangement_id = helpers.last_id(cursor)
        return audit_row(
            conn,
            actor,
            "supervision.arrangement_created",
            "supervision_arrangements",
            arrangement_id,
        )


def transition_arrangement(
    store: Store, actor: str, arrangement_id: object, *, to_status: object, on: object = None
) -> Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", ARRANGEMENT_STATUSES)
    day = validation.optional_date(on, "on") or date.today()
    with store.write() as conn:
        row = helpers.get_row(conn, "supervision_arrangements", arrangement_id)
        current = str(row["status"])
        allowed = {"active": {"paused", "ended"}, "paused": {"active", "ended"}, "ended": set()}
        if status not in allowed[current]:
            raise StateError(f"supervision arrangement cannot move {current} -> {status}")
        if status == "active":
            clash = helpers.first_row(
                conn,
                "SELECT id FROM supervision_arrangements WHERE supervisee_staff_id = ?"
                " AND status = 'active' AND id != ?",
                (row["supervisee_staff_id"], arrangement_id),
            )
            if clash is not None:
                raise RuleError("supervisee already has another active arrangement")
        if status == "ended":
            open_actions = helpers.row_count(
                conn,
                "supervision_actions a JOIN supervision_sessions s"
                " ON s.id = a.session_id WHERE s.arrangement_id = ?"
                " AND a.status IN ('open', 'deferred')",
                (arrangement_id,),
            )
            if open_actions:
                raise RuleError(
                    f"cannot end arrangement with {open_actions} open supervision action(s)"
                )
        helpers.update_fields(
            conn,
            "supervision_arrangements",
            arrangement_id,
            "status ends_on",
            (status, day.isoformat() if status == "ended" else row["ends_on"]),
        )
        return audit_row(
            conn,
            actor,
            "supervision.arrangement_transition",
            "supervision_arrangements",
            arrangement_id,
            status,
        )


list_arrangements = listing.row_lister(
    "supervision_arrangements a JOIN staff se ON se.id = a.supervisee_staff_id JOIN staff "
    "su ON su.id = a.supervisor_staff_id|a.id|status:object",
    "a.*, se.name AS supervisee_name, su.name AS supervisor_name",
    ("choice:a.status:status", ARRANGEMENT_STATUSES),
)


def schedule_session(
    store: Store,
    actor: str,
    *,
    arrangement_id: object,
    scheduled_on: object,
    mode: object = "in_person",
) -> Record:
    actor, day = helpers.actor_date(actor, scheduled_on, "scheduled_on")
    session_mode = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    with store.write() as conn:
        arrangement = helpers.get_row(conn, "supervision_arrangements", arrangement_id)
        if arrangement["status"] != "active":
            raise StateError("supervision sessions require an active arrangement")
        if day.isoformat() < str(arrangement["starts_on"]):
            raise RuleError("session is scheduled before the arrangement starts")
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM supervision_sessions WHERE arrangement_id = ? AND scheduled_on = ?",
            (arrangement_id, day.isoformat()),
        )
        if duplicate is not None:
            raise RuleError("a supervision session is already scheduled that day")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO supervision_sessions (arrangement_id, scheduled_on, mode,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (arrangement_id, day.isoformat(), session_mode, now, now),
        )
        session_id = helpers.last_id(cursor)
        return audit_row(
            conn, actor, "supervision.session_scheduled", "supervision_sessions", session_id
        )


def transition_session(
    store: Store,
    actor: str,
    session_id: object,
    *,
    to_status: object,
    held_on: object = None,
    duration_minutes: object = None,
    matters_reviewed: object = 0,
    wellbeing_discussed: object = False,
    summary: object = "",
    cancel_reason: object = "",
) -> Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", SESSION_STATUSES)
    held = validation.optional_date(held_on, "held_on")
    duration = (
        validation.require_int(duration_minutes, "duration_minutes", minimum=5, maximum=480)
        if duration_minutes is not None
        else None
    )
    matters = validation.require_int(matters_reviewed, "matters_reviewed", minimum=0, maximum=200)
    if not isinstance(wellbeing_discussed, bool):
        raise RuleError("wellbeing_discussed must be a boolean")
    summary_text = validation.optional_text(summary, "summary")
    reason = validation.optional_text(cancel_reason, "cancel_reason", max_len=300)
    with store.write() as conn:
        row = helpers.get_row(conn, "supervision_sessions", session_id)
        if row["status"] != "scheduled":
            raise StateError(f"supervision session is already {row['status']}")
        if status == "scheduled":
            raise StateError("supervision session is already scheduled")
        if status == "held":
            effective_held = held or date.fromisoformat(str(row["scheduled_on"]))
            if duration is None:
                raise RuleError("a held supervision session requires duration_minutes")
        else:
            effective_held = None
            if status == "cancelled" and not reason:
                raise RuleError("cancelling a supervision session requires a reason")
        helpers.update_fields(
            conn,
            "supervision_sessions",
            session_id,
            "status held_on duration_minutes matters_reviewed "
            "wellbeing_discussed summary cancel_reason",
            (
                status,
                effective_held.isoformat() if effective_held else None,
                duration if status == "held" else None,
                matters if status == "held" else 0,
                1 if status == "held" and wellbeing_discussed else 0,
                summary_text,
                reason,
            ),
        )
        return audit_row(
            conn,
            actor,
            "supervision.session_transition",
            "supervision_sessions",
            session_id,
            status,
        )


list_sessions = listing.row_lister(
    "supervision_sessions|scheduled_on, id|arrangement_id:object status:object",
    "*",
    ("eq:arrangement_id;choice:status", SESSION_STATUSES),
)


def add_action(
    store: Store,
    actor: str,
    *,
    session_id: object,
    title: object,
    owner_staff_id: object = None,
    due_on: object = None,
) -> Record:
    actor, text = helpers.actor_text(actor, title, "title")
    due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        session = helpers.get_row(conn, "supervision_sessions", session_id)
        if session["status"] != "held":
            raise StateError("supervision actions come from a held session")
        arrangement = helpers.get_row(
            conn, "supervision_arrangements", int(session["arrangement_id"])
        )
        owner = owner_staff_id if owner_staff_id is not None else arrangement["supervisee_staff_id"]
        helpers.get_row(conn, "staff", owner)
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO supervision_actions (session_id, title, owner_staff_id, due_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, text, owner, due.isoformat() if due else None, now, now),
        )
        action_id = helpers.last_id(cursor)
        return audit_row(conn, actor, "supervision.action_added", "supervision_actions", action_id)


def transition_action(
    store: Store,
    actor: str,
    action_id: object,
    *,
    to_status: object,
    evidence: object = "",
    on: object = None,
    due_on: object = None,
) -> Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", ACTION_STATUSES)
    ev = validation.optional_text(evidence, "evidence")
    day = validation.optional_date(on, "on") or date.today()
    new_due = validation.optional_date(due_on, "due_on")
    with store.write() as conn:
        row = helpers.get_row(conn, "supervision_actions", action_id)
        current = str(row["status"])
        allowed = {
            "open": {"done", "deferred", "dropped"},
            "deferred": {"open", "done", "dropped"},
            "done": set(),
            "dropped": set(),
        }
        if status not in allowed[current]:
            raise StateError(f"supervision action cannot move {current} -> {status}")
        if status == "done" and not (ev or row["evidence"]):
            raise RuleError("completing a supervision action requires evidence")
        if status == "deferred" and new_due is None:
            raise RuleError("deferring a supervision action requires a new due_on")
        helpers.update_fields(
            conn,
            "supervision_actions",
            action_id,
            "status evidence due_on completed_on",
            (
                status,
                ev or row["evidence"],
                new_due.isoformat() if new_due else row["due_on"],
                day.isoformat() if status in ("done", "dropped") else None,
            ),
        )
        return audit_row(
            conn, actor, "supervision.action_transition", "supervision_actions", action_id, status
        )


def list_actions(store: Store, *, status: object = None, as_of: object = None) -> list[Record]:
    day = validation.optional_date(as_of, "as_of") or date.today()
    sql = "SELECT * FROM supervision_actions"
    params: list[Any] = []
    if status is not None:
        sql += " WHERE status = ?"
        params.append(validation.require_choice(status, "status", ACTION_STATUSES))
    rows = store.conn.execute(sql + " ORDER BY due_on IS NULL, due_on, id", params).fetchall()
    result = []
    for row in rows:
        entry = helpers.row_dict(row)
        entry["overdue"] = bool(
            entry["status"] in ("open", "deferred")
            and entry["due_on"]
            and entry["due_on"] < day.isoformat()
        )
        result.append(entry)
    return result


def _supervision_report_body(store: Store, day: date) -> Record:
    conn = store.conn
    arrangements = list_arrangements(store, status="active")
    entries = []
    overdue = []
    for arrangement in arrangements:
        last = helpers.must_row(
            conn,
            "SELECT MAX(held_on) AS last_held, COUNT(*) AS held FROM supervision_sessions"
            " WHERE arrangement_id = ? AND status = 'held'",
            (arrangement["id"],),
        )
        last_held = last["last_held"]
        base = date.fromisoformat(str(last_held or arrangement["starts_on"]))
        due = base + timedelta(days=int(arrangement["cadence_days"]))
        next_scheduled = helpers.must_row(
            conn,
            "SELECT MIN(scheduled_on) AS nxt FROM supervision_sessions"
            " WHERE arrangement_id = ? AND status = 'scheduled' AND scheduled_on >= ?",
            (arrangement["id"], day.isoformat()),
        )["nxt"]
        entry = {
            **arrangement,
            "sessions_held": int(last["held"]),
            "last_held_on": last_held,
            "next_due_on": due.isoformat(),
            "next_scheduled_on": next_scheduled,
            "overdue": due < day and not next_scheduled,
            "days_overdue": max(0, (day - due).days) if due < day else 0,
        }
        entries.append(entry)
        if entry["overdue"]:
            overdue.append(entry)
    unsupervised = helpers.query_dicts(
        conn,
        "SELECT s.id, s.name, s.role FROM staff s WHERE s.active = 1"
        " AND s.role IN ('attorney', 'paralegal', 'intake_worker')"
        " AND NOT EXISTS (SELECT 1 FROM supervision_arrangements a"
        " WHERE a.supervisee_staff_id = s.id AND a.status = 'active')"
        " ORDER BY s.id",
    )
    supervisor_load = helpers.query_dicts(
        conn,
        "SELECT su.id AS supervisor_staff_id, su.name AS supervisor_name,"
        " COUNT(*) AS supervisees FROM supervision_arrangements a"
        " JOIN staff su ON su.id = a.supervisor_staff_id"
        " WHERE a.status = 'active' GROUP BY su.id, su.name ORDER BY supervisees DESC",
    )
    actions = list_actions(store, as_of=day)
    held = conn.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(duration_minutes), 0) AS minutes,"
        " COALESCE(SUM(matters_reviewed), 0) AS matters,"
        " COALESCE(SUM(wellbeing_discussed), 0) AS wellbeing"
        " FROM supervision_sessions WHERE status = 'held'"
    ).fetchone()
    return {
        "as_of": day.isoformat(),
        "active_arrangements": len(entries),
        "arrangements": entries,
        "overdue": overdue,
        "unsupervised_caseworkers": unsupervised,
        "supervisor_load": supervisor_load,
        "sessions_held": int(held["n"]),
        "supervision_minutes": int(held["minutes"]),
        "matters_reviewed": int(held["matters"]),
        "wellbeing_discussed_sessions": int(held["wellbeing"]),
        "open_actions": sum(1 for a in actions if a["status"] in ("open", "deferred")),
        "overdue_actions": [a for a in actions if a["overdue"]],
        "compliance_bp": (
            round(10000 * (len(entries) - len(overdue)) / len(entries)) if entries else None
        ),
    }


supervision_report = listing.report_maker(_supervision_report_body)
