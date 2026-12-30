"""Clinic sessions: group clinics with staff, interpreters, bookings.

A session is a scheduled clinic block (advice clinic, document
workshop, outreach day) with a seat capacity. Bookings fill seats in
order and overflow onto a waitlist that promotes automatically when a
seat frees. Staff and interpreters assigned to a session are checked
against their appointments and other sessions, so nobody is
double-booked. Language coverage is computed per booking: when no
assigned staff member or interpreter covers the client's language the
booking is flagged ``interpreter_needed`` rather than silently
assuming coverage. Operations only; sessions coordinate attendance,
they do not assess any case.
"""

from datetime import timedelta
from typing import cast

from . import helpers, validation
from .entries import Conn, OptText, Record, Row
from .errors import RuleError, StateError, ValidationError
from .session_rules import (
    check_interpreter_free,
    check_person_free,
    check_staff_free,
    session_times,
)
from .session_views import session_detail
from .store import Store

SESSION_STAFF_ROLES = ("lead", "support")
BOOKING_OUTCOMES = ("attended", "no_show", "cancelled")


def create_session(
    store: Store,
    actor: str,
    *,
    title: str,
    starts_at: object,
    ends_at: object,
    capacity: int,
    max_session_hours: int,
    issue_area: OptText = None,
    mode: str = "in_person",
    location: str = "",
    lead_staff_id: int | None = None,
    staff_ids: list[int] | None = None,
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    mode = validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    location, capacity = helpers.note_int(
        location, "location", capacity, "capacity", 1, 500, note_max_len=300
    )
    if issue_area is not None:
        issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    # The longest session is the clinic's own choice, stated on every
    # session; the program invents no maximum of its own.
    max_hours = validation.require_int(max_session_hours, "max_session_hours", 1, 168)
    if ends - starts > timedelta(hours=max_hours):
        raise ValidationError(
            f"sessions may last at most {max_hours} hours (the clinic's max_session_hours)"
        )
    assignments: list[tuple[int, str]] = []
    if lead_staff_id is not None:
        assignments.append((lead_staff_id, "lead"))
    for staff_id in staff_ids or []:
        if staff_id != lead_staff_id:
            assignments.append((staff_id, "support"))
    if len({sid for sid, _ in assignments}) != len(assignments):
        raise ValidationError("staff_ids must not repeat")
    with store.write() as conn:
        for staff_id, _role in assignments:
            staff = helpers.get_row(conn, "staff", staff_id)
            if not staff["active"]:
                raise RuleError(f"staff {staff_id} is inactive")
            check_staff_free(conn, staff_id, starts, ends)
        session_id = helpers.insert_fields(
            conn,
            "clinic_sessions",
            "title issue_area mode location starts_at ends_at capacity",
            (title, issue_area, mode, location, starts.isoformat(), ends.isoformat(), capacity),
        )
        for staff_id, role in assignments:
            conn.execute(
                "INSERT INTO session_staff (session_id, staff_id, role, created_at)"
                " VALUES (?, ?, ?, ?)",
                (session_id, staff_id, role, helpers.now_iso()),
            )
        helpers.audit(conn, actor, "session.create", "clinic_sessions", session_id, title)
        return session_detail(conn, session_id)


def _require_scheduled(conn: Conn, session_id: int) -> Row:
    session = helpers.get_row(conn, "clinic_sessions", session_id)
    if session["status"] != "scheduled":
        raise StateError(f"session {session_id} is {session['status']}")
    return session


def assign_staff(
    store: Store, actor: str, session_id: int, *, staff_id: int, role: str = "support"
) -> Record:
    actor, role = helpers.actor_choice(actor, role, "role", SESSION_STAFF_ROLES)
    with store.write() as conn:
        session = _require_scheduled(conn, session_id)
        staff = helpers.get_row(conn, "staff", staff_id)
        if not staff["active"]:
            raise RuleError(f"staff {staff_id} is inactive")
        starts, ends = session_times(session)
        check_staff_free(conn, staff_id, starts, ends, exclude_session=session_id)
        existing = helpers.first_row(
            conn,
            "SELECT id FROM session_staff WHERE session_id = ? AND staff_id = ?",
            (session_id, staff_id),
        )
        if existing:
            raise RuleError(f"staff {staff_id} already assigned to session {session_id}")
        conn.execute(
            "INSERT INTO session_staff (session_id, staff_id, role, created_at)"
            " VALUES (?, ?, ?, ?)",
            (session_id, staff_id, role, helpers.now_iso()),
        )
        helpers.audit(
            conn, actor, "session.assign_staff", "clinic_sessions", session_id, f"staff={staff_id}"
        )
        return session_detail(conn, session_id)


def assign_interpreter(
    store: Store, actor: str, session_id: int, *, interpreter_id: int, language: str
) -> Record:
    """Book an interpreter for one language at a session."""
    actor = helpers.require_actor(actor)
    language = validation.require_language(language)
    with store.write() as conn:
        session = _require_scheduled(conn, session_id)
        interpreter = helpers.get_row(conn, "interpreters", interpreter_id)
        if not interpreter["active"]:
            raise RuleError(f"interpreter {interpreter_id} is inactive")
        if language not in interpreter["languages"].split(","):
            raise RuleError(f"interpreter {interpreter_id} does not cover '{language}'")
        if session["mode"] not in interpreter["modes"].split(","):
            raise RuleError(f"interpreter {interpreter_id} does not work by {session['mode']}")
        starts, ends = session_times(session)
        check_interpreter_free(conn, interpreter_id, starts, ends, exclude_session=session_id)
        existing = helpers.first_row(
            conn,
            "SELECT id FROM session_interpreters"
            " WHERE session_id = ? AND interpreter_id = ? AND language = ?",
            (session_id, interpreter_id, language),
        )
        if existing:
            raise RuleError(
                f"interpreter {interpreter_id} already booked for '{language}'"
                f" at session {session_id}"
            )
        conn.execute(
            "INSERT INTO session_interpreters (session_id, interpreter_id, language, created_at)"
            " VALUES (?, ?, ?, ?)",
            (session_id, interpreter_id, language, helpers.now_iso()),
        )
        helpers.audit(
            conn,
            actor,
            "session.assign_interpreter",
            "clinic_sessions",
            session_id,
            f"interpreter={interpreter_id} language={language}",
        )
        return session_detail(conn, session_id)


def book_session(
    store: Store,
    actor: str,
    session_id: int,
    *,
    person_id: int,
    booked_on: object,
    intake_id: int | None = None,
    matter_id: int | None = None,
) -> Record:
    """Book a seat, or waitlist when the session is full."""
    actor, booked = helpers.actor_date(actor, booked_on, "booked_on")
    validation.require_not_future(booked, "booked_on")
    with store.write() as conn:
        session = _require_scheduled(conn, session_id)
        person = helpers.get_row(conn, "persons", person_id)
        if intake_id is not None:
            intake = helpers.get_row(conn, "intakes", intake_id)
            if intake["person_id"] != person_id:
                raise RuleError("booking person does not match the intake's applicant")
            if session["issue_area"] and intake["issue_area"] != session["issue_area"]:
                raise RuleError(
                    f"session is for {session['issue_area']}; intake is {intake['issue_area']}"
                )
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if matter["status"] == "closed":
                raise StateError(f"matter {matter_id} is closed; cannot book sessions")
            if matter["person_id"] != person_id:
                raise RuleError("booking person does not match the matter's client")
            if session["issue_area"] and matter["issue_area"] != session["issue_area"]:
                raise RuleError(
                    f"session is for {session['issue_area']}; matter is {matter['issue_area']}"
                )
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM session_bookings WHERE session_id = ? AND person_id = ?"
            " AND status IN ('booked', 'waitlisted')",
            (session_id, person_id),
        )
        if duplicate:
            raise RuleError(f"person {person_id} already has booking {duplicate['id']}")
        starts, ends = session_times(session)
        check_person_free(conn, person_id, starts, ends)
        booked_count = helpers.row_count(
            conn, "session_bookings WHERE session_id = ? AND status = 'booked'", (session_id,)
        )
        if booked_count < session["capacity"]:
            status, position = "booked", None
        else:
            waiting = helpers.row_count(
                conn,
                "session_bookings WHERE session_id = ? AND status = 'waitlisted'",
                (session_id,),
            )
            status, position = "waitlisted", int(waiting) + 1
        booking_id = helpers.insert_fields(
            conn,
            "session_bookings",
            "session_id person_id intake_id matter_id status booked_on waitlist_position",
            (session_id, person_id, intake_id, matter_id, status, booked.isoformat(), position),
        )
        helpers.audit(conn, actor, "session.book", "session_bookings", booking_id, status)
        detail = session_detail(conn, session_id)
        booking = next(b for b in detail["bookings"] if b["id"] == booking_id)
        booking["person_language"] = person["language"]
        return cast(Record, booking)


def _promote_waitlist(conn: Conn, actor: str, session_id: int) -> int | None:
    session = helpers.get_row(conn, "clinic_sessions", session_id)
    booked_count = helpers.row_count(
        conn, "session_bookings WHERE session_id = ? AND status = 'booked'", (session_id,)
    )
    if booked_count >= session["capacity"]:
        return None
    nxt = helpers.first_row(
        conn,
        "SELECT id FROM session_bookings WHERE session_id = ? AND status = 'waitlisted'"
        " ORDER BY waitlist_position, id LIMIT 1",
        (session_id,),
    )
    if nxt is None:
        return None
    helpers.update_fields(
        conn, "session_bookings", nxt["id"], "status waitlist_position", ("booked", None)
    )
    # Renumber the remaining waitlist so positions stay 1..n.
    waiting = conn.execute(
        "SELECT id FROM session_bookings WHERE session_id = ? AND status = 'waitlisted'"
        " ORDER BY waitlist_position, id",
        (session_id,),
    ).fetchall()
    for index, row in enumerate(waiting, start=1):
        # Renumbering deliberately does not bump updated_at; raw update.
        conn.execute(
            "UPDATE session_bookings SET waitlist_position = ? WHERE id = ?", (index, row["id"])
        )
    helpers.audit(conn, actor, "session.promote", "session_bookings", int(nxt["id"]), "waitlist")
    return int(nxt["id"])


def resolve_booking(
    store: Store, actor: str, booking_id: int, *, outcome: str, note: str = ""
) -> Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", BOOKING_OUTCOMES)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        booking = helpers.get_row(conn, "session_bookings", booking_id)
        if booking["status"] not in ("booked", "waitlisted"):
            raise StateError(f"booking {booking_id} is already {booking['status']}")
        if outcome in ("attended", "no_show") and booking["status"] != "booked":
            raise StateError(f"booking {booking_id} is waitlisted; it cannot be {outcome}")
        if outcome in ("attended", "no_show"):
            session_row = helpers.get_row(conn, "clinic_sessions", booking["session_id"])
            starts, _ends = session_times(session_row)
            validation.require_moment_not_future(starts, "starts_at")
        was_booked = booking["status"] == "booked"
        helpers.update_fields(
            conn,
            "session_bookings",
            booking_id,
            "status waitlist_position outcome_note",
            (outcome, None, note),
        )
        helpers.audit(
            conn, actor, "session.resolve_booking", "session_bookings", booking_id, outcome
        )
        promoted = None
        session = helpers.get_row(conn, "clinic_sessions", booking["session_id"])
        if was_booked and outcome == "cancelled" and session["status"] == "scheduled":
            promoted = _promote_waitlist(conn, actor, booking["session_id"])
        result = helpers.row_dict(helpers.get_row(conn, "session_bookings", booking_id))
        result["promoted_booking_id"] = promoted
        return result


def cancel_session(store: Store, actor: str, session_id: int, *, reason: str) -> Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        _require_scheduled(conn, session_id)
        helpers.update_fields(conn, "clinic_sessions", session_id, "status", ("cancelled",))
        conn.execute(
            "UPDATE session_bookings SET status = 'cancelled', waitlist_position = NULL,"
            " outcome_note = ?, updated_at = ?"
            " WHERE session_id = ? AND status IN ('booked', 'waitlisted')",
            (f"session cancelled: {reason}", helpers.now_iso(), session_id),
        )
        helpers.audit(conn, actor, "session.cancel", "clinic_sessions", session_id, reason)
        return session_detail(conn, session_id)


def complete_session(store: Store, actor: str, session_id: int) -> Record:
    """Complete once every booked seat has an attendance outcome."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        session = _require_scheduled(conn, session_id)
        starts, _ends = session_times(session)
        validation.require_moment_not_future(starts, "starts_at")
        unresolved = helpers.row_count(
            conn, "session_bookings WHERE session_id = ? AND status = 'booked'", (session_id,)
        )
        if unresolved:
            raise RuleError(
                f"{unresolved} booked seat(s) have no attendance outcome;"
                " resolve bookings before completing the session"
            )
        conn.execute(
            "UPDATE session_bookings SET status = 'cancelled', waitlist_position = NULL,"
            " outcome_note = 'session completed while waitlisted', updated_at = ?"
            " WHERE session_id = ? AND status = 'waitlisted'",
            (helpers.now_iso(), session_id),
        )
        helpers.update_fields(conn, "clinic_sessions", session_id, "status", ("completed",))
        helpers.audit(conn, actor, "session.complete", "clinic_sessions", session_id)
        return session_detail(conn, session_id)


def resize_session(store: Store, actor: str, session_id: int, *, capacity: int) -> Record:
    """Change seat capacity; growing promotes the waitlist in order.

    Shrinking below the number already booked is refused rather than
    unbooking clients.
    """
    actor, capacity = helpers.actor_int(actor, capacity, "capacity", 1, 500)
    with store.write() as conn:
        _require_scheduled(conn, session_id)
        booked = helpers.row_count(
            conn, "session_bookings WHERE session_id = ? AND status = 'booked'", (session_id,)
        )
        if capacity < booked:
            raise RuleError(f"capacity {capacity} is below {booked} already-booked seat(s)")
        helpers.update_fields(conn, "clinic_sessions", session_id, "capacity", (capacity,))
        helpers.audit(
            conn, actor, "session.resize", "clinic_sessions", session_id, f"capacity={capacity}"
        )
        promoted = []
        while True:
            booking_id = _promote_waitlist(conn, actor, session_id)
            if booking_id is None:
                break
            promoted.append(booking_id)
        detail = session_detail(conn, session_id)
        detail["promoted_booking_ids"] = promoted
        return detail


def book_waitlist_entry(
    store: Store, actor: str, session_id: int, *, entry_id: int, booked_on: object
) -> Record:
    """Book a waitlisted intake into a clinic session.

    The entry stays on the triage waitlist (a session seat is not a
    matter offer); this only reserves attendance so the clinic can
    see and screen the person in person.
    """
    actor = helpers.require_actor(actor)
    entry = helpers.get_row(store.conn, "waitlist_entries", entry_id)
    if entry["status"] not in ("waiting", "offered"):
        raise StateError(f"waitlist entry {entry_id} is {entry['status']}")
    intake = helpers.get_row(store.conn, "intakes", int(entry["intake_id"]))
    booking = book_session(
        store,
        actor,
        session_id,
        person_id=int(intake["person_id"]),
        booked_on=booked_on,
        intake_id=int(entry["intake_id"]),
    )
    booking["waitlist_entry_id"] = entry_id
    return booking


from .session_views import (  # noqa: E402, I001
    get_session as get_session,
    interpreter_needs as interpreter_needs,
    list_sessions as list_sessions,
    session_report as session_report,
)
