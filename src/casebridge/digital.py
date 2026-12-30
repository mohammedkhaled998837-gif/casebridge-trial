"""Digital inclusion support sessions.

Drop-in or booked sessions helping people get online: topics, skill
confidence before/after (1-5), and device loans that must come back.
Attendees need no person record, keeping the barrier low; aggregates
report attendance and confidence gain, never case detail.
"""

from typing import Any

from . import helpers, listing, validation
from .entries import Record
from .errors import RuleError, StateError
from .store import Store

TOPICS = tuple(
    "basics email benefits_online health_online job_search safety video_calls forms other".split()
)
SESSION_STATUSES = ("planned", "held", "cancelled")


def schedule_session(
    store: Store,
    actor: str,
    *,
    title: str,
    starts_at: object,
    ends_at: object,
    topic: str = "basics",
    premises_id: int | None = None,
    lead_staff_id: int | None = None,
    capacity: int = 10,
    note: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title", 200)
    topic = validation.require_choice(topic, "topic", TOPICS)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise RuleError("ends_at must be after starts_at")
    capacity = validation.require_int(capacity, "capacity", minimum=1, maximum=500)
    with store.write() as conn:
        if premises_id is not None:
            premises = helpers.get_row(conn, "premises", premises_id)
            if not premises["active"]:
                raise StateError(f"premises {premises_id} is inactive")
            clash = helpers.overlapping_rows(
                conn.execute(
                    "SELECT id, starts_at, ends_at FROM digital_sessions"
                    " WHERE premises_id = ? AND status = 'planned'",
                    (premises_id,),
                ).fetchall(),
                starts,
                ends,
            )
            if clash:
                raise RuleError(
                    f"session overlaps planned session {clash[0]['id']} at these premises"
                )
        if lead_staff_id is not None:
            helpers.get_row(conn, "staff", lead_staff_id)
            clash = helpers.overlapping_rows(
                conn.execute(
                    "SELECT id, starts_at, ends_at FROM digital_sessions"
                    " WHERE lead_staff_id = ? AND status = 'planned'",
                    (lead_staff_id,),
                ).fetchall(),
                starts,
                ends,
            )
            if clash:
                raise RuleError(f"lead staff already runs session {clash[0]['id']} then")
        return helpers.insert_row(
            conn,
            actor,
            "digital_sessions",
            "digital.session_schedule",
            title=title,
            topic=topic,
            starts_at=starts.isoformat(),
            ends_at=ends.isoformat(),
            premises_id=premises_id,
            lead_staff_id=lead_staff_id,
            capacity=capacity,
            note=validation.optional_text(note, "note"),
            audit_detail=topic,
        )


def transition_session(
    store: Store, actor: str, session_id: int, status: str, *, reason: str = ""
) -> Record:
    actor, status = helpers.actor_choice(actor, status, "status", ("held", "cancelled"))
    with store.write() as conn:
        session = helpers.get_row(conn, "digital_sessions", session_id)
        if session["status"] != "planned":
            raise StateError(f"session {session_id} is already {session['status']}")
        if status == "cancelled":
            reason = validation.require_text(reason, "reason", max_len=500)
            loans = helpers.row_count(
                conn,
                "digital_attendees WHERE session_id = ?"
                " AND device_id != '' AND device_returned_on IS NULL",
                (session_id,),
            )
            if loans:
                raise StateError(f"session {session_id} has {loans} device(s) still out")
        return helpers.update_row(
            conn,
            actor,
            "digital_sessions",
            session_id,
            "digital.session_transition",
            status=status,
            cancel_reason=validation.optional_text(reason, "reason"),
            audit_detail=status,
        )


def book_attendee(
    store: Store,
    actor: str,
    *,
    session_id: int,
    person_id: int | None = None,
    display_name: str = "",
    skill_before: int | None = None,
    goal: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    if person_id is None and not display_name.strip():
        raise RuleError("give a person_id or a display_name for the attendee")
    skill = (
        validation.require_int(skill_before, "skill_before", minimum=1, maximum=5)
        if skill_before is not None
        else None
    )
    with store.write() as conn:
        session = helpers.get_row(conn, "digital_sessions", session_id)
        if session["status"] != "planned":
            raise StateError(f"session {session_id} is {session['status']}")
        if person_id is not None:
            helpers.get_row(conn, "persons", person_id)
            duplicate = conn.execute(
                "SELECT id FROM digital_attendees WHERE session_id = ? AND person_id = ?",
                (session_id, person_id),
            ).fetchone()
            if duplicate:
                raise RuleError(f"person {person_id} is already booked on session {session_id}")
        booked = helpers.row_count(conn, "digital_attendees WHERE session_id = ?", (session_id,))
        if booked >= int(session["capacity"]):
            raise RuleError(f"session {session_id} is full ({session['capacity']} places)")
        return helpers.insert_row(
            conn,
            actor,
            "digital_attendees",
            "digital.attendee_book",
            session_id=session_id,
            person_id=person_id,
            display_name=validation.optional_text(display_name, "display_name", max_len=200),
            skill_before=skill,
            goal=validation.optional_text(goal, "goal"),
        )


def record_attendance(
    store: Store,
    actor: str,
    attendee_id: int,
    *,
    attended: bool = True,
    skill_after: int | None = None,
    device_id: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    skill = (
        validation.require_int(skill_after, "skill_after", minimum=1, maximum=5)
        if skill_after is not None
        else None
    )
    with store.write() as conn:
        attendee = helpers.get_row(conn, "digital_attendees", attendee_id)
        session = helpers.get_row(conn, "digital_sessions", int(attendee["session_id"]))
        if session["status"] == "cancelled":
            raise StateError("session was cancelled")
        if device_id:
            out = conn.execute(
                "SELECT id FROM digital_attendees WHERE device_id = ?"
                " AND device_returned_on IS NULL AND id != ?",
                (device_id, attendee_id),
            ).fetchone()
            if out:
                raise RuleError(f"device {device_id} is already out (attendee {out['id']})")
        conn.execute(
            "UPDATE digital_attendees SET attended = ?, skill_after = COALESCE(?, skill_after),"
            " device_id = CASE WHEN ? != '' THEN ? ELSE device_id END, updated_at = ?"
            " WHERE id = ?",
            (int(attended), skill, device_id, device_id, helpers.now_iso(), attendee_id),
        )
        helpers.audit(
            conn,
            actor,
            "digital.attendance",
            "digital_attendees",
            attendee_id,
            "attended" if attended else "absent",
        )
        return helpers.row_dict(helpers.get_row(conn, "digital_attendees", attendee_id))


def return_device(store: Store, actor: str, attendee_id: int, *, on: object = None) -> Record:
    actor, when = helpers.actor_day(actor, on, "on")
    validation.require_not_future(when, "on")
    with store.write() as conn:
        attendee = helpers.get_row(conn, "digital_attendees", attendee_id)
        if not attendee["device_id"]:
            raise StateError(f"attendee {attendee_id} has no device on loan")
        if attendee["device_returned_on"] is not None:
            raise StateError("device already returned")
        return helpers.update_row(
            conn,
            actor,
            "digital_attendees",
            attendee_id,
            "digital.device_return",
            device_returned_on=when.isoformat(),
        )


list_sessions = listing.row_lister(
    "digital_sessions s LEFT JOIN digital_attendees a ON a.session_id = s.id|s.starts_at|"
    "status:str? topic:str?",
    "s.*, COUNT(a.id) AS booked, COALESCE(SUM(a.attended), 0) AS attended_count",
    ("choice:s.status:status;choice:s.topic:topic", SESSION_STATUSES, TOPICS),
    group="s.id",
)


def digital_report(store: Store, *, since: object = None, until: object = None) -> Record:
    clauses = ["s.status = 'held'"]
    params: list[Any] = []
    if since is not None:
        clauses.append("s.starts_at >= ?")
        params.append(validation.parse_date(since, "since").isoformat())
    if until is not None:
        clauses.append("s.starts_at <= ?")
        params.append(validation.parse_date(until, "until").isoformat() + "T23:59:59")
    where = " AND ".join(clauses)
    totals = store.conn.execute(
        "SELECT COUNT(DISTINCT s.id) AS sessions, COUNT(a.id) AS booked,"
        " COALESCE(SUM(a.attended), 0) AS attended,"
        " AVG(CASE WHEN a.attended = 1 THEN a.skill_before END) AS mean_before,"
        " AVG(CASE WHEN a.attended = 1 THEN a.skill_after END) AS mean_after"
        " FROM digital_sessions s LEFT JOIN digital_attendees a ON a.session_id = s.id"
        f" WHERE {where}",
        params,
    ).fetchone()
    by_topic = helpers.rows_dict(
        store.conn.execute(
            "SELECT s.topic, COUNT(DISTINCT s.id) AS sessions,"
            " COALESCE(SUM(a.attended), 0) AS attended"
            " FROM digital_sessions s LEFT JOIN digital_attendees a ON a.session_id = s.id"
            f" WHERE {where} GROUP BY s.topic ORDER BY attended DESC",
            params,
        ).fetchall()
    )
    devices_out = helpers.rows_dict(
        store.conn.execute(
            "SELECT a.id AS attendee_id, a.device_id, a.session_id, s.starts_at"
            " FROM digital_attendees a JOIN digital_sessions s ON s.id = a.session_id"
            " WHERE a.device_id != '' AND a.device_returned_on IS NULL ORDER BY s.starts_at"
        ).fetchall()
    )
    mean_before = totals["mean_before"]
    mean_after = totals["mean_after"]
    return {
        "sessions_held": totals["sessions"],
        "booked": totals["booked"],
        "attended": totals["attended"],
        "attendance_rate_pct": (
            round(100.0 * totals["attended"] / totals["booked"], 1) if totals["booked"] else None
        ),
        "mean_skill_before": round(mean_before, 2) if mean_before is not None else None,
        "mean_skill_after": round(mean_after, 2) if mean_after is not None else None,
        "mean_skill_gain": (
            round(mean_after - mean_before, 2)
            if mean_before is not None and mean_after is not None
            else None
        ),
        "by_topic": by_topic,
        "devices_out": devices_out,
    }
