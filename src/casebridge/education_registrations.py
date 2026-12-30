"""Education registrations, waitlist promotion and reporting."""

from datetime import date
from typing import Any

from . import entries, helpers, listing, validation
from .errors import ConflictError, RuleError, StateError
from .store import Store

REGISTRATION_STATUSES = ("registered", "waitlisted", "attended", "no_show", "cancelled")


def register(
    store: Store,
    actor: str,
    *,
    session_id: object,
    person_id: object = None,
    display_name: object = "",
    contact_channel: object = "",
    registered_on: object = None,
    confidence_before: object = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    name = validation.optional_text(display_name, "display_name", max_len=200)
    channel = validation.optional_text(contact_channel, "contact_channel", max_len=100)
    day = validation.as_of_day(registered_on, "registered_on")
    confidence = (
        validation.require_int(confidence_before, "confidence_before", minimum=1, maximum=5)
        if confidence_before is not None
        else None
    )
    if person_id is None and not name:
        raise RuleError("registration requires a person_id or a display_name")
    with store.write() as conn:
        session = helpers.get_row(conn, "education_sessions", session_id)
        if session["status"] not in ("planned", "confirmed"):
            raise StateError("registrations are closed for this session")
        if person_id is not None:
            person = helpers.get_row(conn, "persons", person_id)
            name = name or str(person["full_name"])
            duplicate = conn.execute(
                "SELECT id FROM education_registrations WHERE session_id = ? AND person_id = ?"
                " AND status IN ('registered', 'waitlisted', 'attended')",
                (session_id, person_id),
            ).fetchone()
            if duplicate is not None:
                raise ConflictError("person is already registered for this session")
        booked = helpers.row_count(
            conn,
            "education_registrations WHERE session_id = ? AND status IN ('registered', 'attended')",
            (session_id,),
        )
        status = "registered" if booked < helpers.row_int(session, "capacity") else "waitlisted"
        return helpers.insert_row(
            conn,
            actor,
            "education_registrations",
            "education.registered",
            "session_id person_id display_name contact_channel status registered_on "
            "confidence_before",
            (session_id, person_id, name, channel, status, day.isoformat(), confidence),
            audit_detail=status,
        )


def _promote_waitlist(conn: Any, session_id: int, capacity: int) -> int:
    booked = helpers.row_count(
        conn,
        "education_registrations WHERE session_id = ? AND status IN ('registered', 'attended')",
        (session_id,),
    )
    promoted = 0
    while booked < capacity:
        nxt = conn.execute(
            "SELECT id FROM education_registrations WHERE session_id = ?"
            " AND status = 'waitlisted' ORDER BY registered_on, id LIMIT 1",
            (session_id,),
        ).fetchone()
        if nxt is None:
            break
        helpers.update_fields(conn, "education_registrations", nxt["id"], status="registered")
        booked += 1
        promoted += 1
    return promoted


def resolve_registration(
    store: Store,
    actor: str,
    registration_id: object,
    *,
    to_status: object,
    confidence_after: object = None,
    satisfaction: object = None,
    follow_up_needed: object = False,
    note: object = "",
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, to_status, "status", REGISTRATION_STATUSES)
    if status == "waitlisted":
        raise RuleError("registrations cannot be moved back to the waitlist")
    conf_after = (
        validation.require_int(confidence_after, "confidence_after", minimum=1, maximum=5)
        if confidence_after is not None
        else None
    )
    sat = (
        validation.require_int(satisfaction, "satisfaction", minimum=1, maximum=5)
        if satisfaction is not None
        else None
    )
    if not isinstance(follow_up_needed, bool):
        raise RuleError("follow_up_needed must be a boolean")
    note_v = validation.optional_text(note, "note", max_len=500)
    with store.write() as conn:
        row = helpers.get_row(conn, "education_registrations", registration_id)
        allowed = helpers.transitions(
            "registered>attended,no_show,cancelled;waitlisted>cancelled;attended>;no_show>;cancelled>"
        )
        helpers.check_transition(row["status"], allowed, status, "registration")
        if status != "attended" and (conf_after is not None or sat is not None):
            raise RuleError("confidence/satisfaction are recorded only for attendees")
        helpers.update_fields(
            conn,
            "education_registrations",
            registration_id,
            status=status,
            confidence_after=conf_after if conf_after is not None else row["confidence_after"],
            satisfaction=sat if sat is not None else row["satisfaction"],
            follow_up_needed=1 if follow_up_needed else helpers.row_int(row, "follow_up_needed"),
            note=note_v or row["note"],
        )
        promoted = 0
        if status in ("cancelled", "no_show") and row["status"] == "registered":
            session = helpers.get_row(conn, "education_sessions", row["session_id"])
            if session["status"] in ("planned", "confirmed"):
                promoted = _promote_waitlist(
                    conn, helpers.row_int(row, "session_id"), helpers.row_int(session, "capacity")
                )
        helpers.audit(
            conn,
            actor,
            "education.registration_resolved",
            "education_registrations",
            helpers.row_int(row, "id"),
            status,
        )
        result = helpers.fetch_dict(conn, "education_registrations", registration_id)
        result["promoted_from_waitlist"] = promoted
        return result


list_registrations = listing.row_lister(
    "education_registrations|registered_on, id|session_id:object!",
    "*",
    "parent_only:education_sessions:session_id;eq:session_id",
)


def _education_report_body(store: Store, day: date) -> entries.Record:
    conn = store.conn
    sessions = helpers.select_rows(conn, "education_sessions ORDER BY id")
    delivered = entries.select(sessions, "status=delivered")
    upcoming = [
        s
        for s in sessions
        if s["status"] in ("planned", "confirmed") and str(s["starts_at"])[:10] >= day.isoformat()
    ]
    overdue_open = [
        s
        for s in sessions
        if s["status"] in ("planned", "confirmed") and str(s["starts_at"])[:10] < day.isoformat()
    ]
    regs = helpers.select_rows(conn, "education_registrations")
    attended = entries.select(regs, "status=attended")
    no_shows = entries.select(regs, "status=no_show")
    gains = [
        helpers.row_int(r, "confidence_after") - helpers.row_int(r, "confidence_before")
        for r in attended
        if r["confidence_before"] is not None and r["confidence_after"] is not None
    ]
    satisfaction = [
        helpers.row_int(r, "satisfaction") for r in attended if r["satisfaction"] is not None
    ]
    by_topic: dict[str, entries.Record] = {}
    for session in delivered:
        bucket = by_topic.setdefault(
            str(session["topic"]), {"topic": session["topic"], "sessions": 0, "attendance": 0}
        )
        bucket["sessions"] += 1
        bucket["attendance"] += int(session["actual_attendance"] or 0)
    by_language: entries.Counts = {}
    for session in delivered:
        by_language[str(session["language"])] = by_language.get(str(session["language"]), 0) + int(
            session["actual_attendance"] or 0
        )
    modules = helpers.select_rows(conn, "education_modules ORDER BY id")
    review_overdue = [
        m
        for m in modules
        if m["status"] == "active"
        and m["review_due_on"]
        and str(m["review_due_on"]) < day.isoformat()
    ]
    resolved = len(attended) + len(no_shows)
    return {
        "as_of": day.isoformat(),
        "totals": {
            "modules": len(modules),
            "active_modules": entries.count(modules, "status=active"),
            "sessions": len(sessions),
            "delivered": len(delivered),
            "upcoming": len(upcoming),
            "cancelled": entries.count(sessions, "status=cancelled"),
            "total_attendance": sum(int(s["actual_attendance"] or 0) for s in delivered),
            "registrations": len(regs),
            "waitlisted": entries.count(regs, "status=waitlisted"),
            "follow_ups_needed": entries.count(regs, "follow_up_needed"),
        },
        "attendance_rate_pct": round(100 * len(attended) / resolved, 1) if resolved else None,
        "mean_confidence_gain": round(sum(gains) / len(gains), 2) if gains else None,
        "confidence_responses": len(gains),
        "mean_satisfaction": (
            round(sum(satisfaction) / len(satisfaction), 2) if satisfaction else None
        ),
        "by_topic": sorted(by_topic.values(), key=lambda b: str(b["topic"])),
        "attendance_by_language": by_language,
        "upcoming_sessions": upcoming,
        "overdue_open_sessions": overdue_open,
        "modules_review_overdue": review_overdue,
    }


education_report = listing.report_maker(_education_report_body)
