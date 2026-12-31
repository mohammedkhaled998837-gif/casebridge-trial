"""External training courses and staff bookings with a waitlist.

Operations only. A course is an external training offer (provider,
dates, capacity, cost per place, advertised CPD minutes); Casebridge
records who booked, who waited, who attended and who did not show.
Attendance here does not award CPD credit by itself — verified CPD
activities are recorded separately under the CPD subsystem, so a
booking can never inflate a compliance figure. Bookings fill places
in order and overflow to a FIFO waitlist; cancelling a booked place
promotes the longest-waiting staff member. A course cannot complete
while booked places are still unresolved, and cannot cancel while
anyone has already attended.
"""

from datetime import date

from . import helpers, history, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

COURSE_STATUSES = ("draft", "open", "cancelled", "completed")
BOOKING_STATUSES = ("booked", "waitlisted", "cancelled", "attended", "no_show")
LIVE_BOOKINGS = ("booked", "waitlisted")


def course_detail(conn: Conn, course_id: int, *, as_of: date | None = None) -> Record:
    course = helpers.row_dict(helpers.get_row(conn, "training_courses", course_id))
    bookings = helpers.select_rows(
        conn, "course_bookings WHERE course_id = ? ORDER BY booked_on, id", (course_id,)
    )
    if as_of:
        history.restore(conn, "training_courses", course, as_of)
        bookings = [b for b in bookings if b["booked_on"] <= as_of.isoformat()]
        for booking in bookings:
            history.restore(conn, "course_bookings", booking, as_of)
            if booking["decided_on"] and booking["decided_on"] > as_of.isoformat():
                booking.update(status="booked", decided_on=None)
    for booking in bookings:
        booking["staff_name"] = str(
            helpers.get_row(conn, "staff", int(booking["staff_id"]))["name"]
        )
    course["bookings"] = bookings
    for status in BOOKING_STATUSES:
        course[f"{status}_count"] = sum(1 for b in bookings if b["status"] == status)
    course["places_left"] = max(
        0, int(course["capacity"]) - int(course["booked_count"]) - int(course["attended_count"])
    )
    course["fill_rate"] = (
        round(
            (int(course["booked_count"]) + int(course["attended_count"])) / int(course["capacity"]),
            3,
        )
        if int(course["capacity"])
        else None
    )
    course["committed_cost_cents"] = int(course["cost_cents"]) * (
        int(course["booked_count"]) + int(course["attended_count"]) + int(course["no_show_count"])
    )
    return course


def add_course(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    starts_on: object,
    ends_on: object,
    provider: str = "",
    capacity: int = 1,
    cost_cents: int = 0,
    cpd_minutes: int = 0,
    location: str = "",
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    title = validation.require_text(title, "title")
    provider = validation.optional_text(provider, "provider")
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends < starts:
        raise ValidationError("ends_on cannot be before starts_on")
    if (ends - starts).days > 60:
        raise ValidationError("a course cannot span more than 60 days")
    capacity = validation.require_int(capacity, "capacity", minimum=1, maximum=1000)
    cost_cents = validation.require_int(cost_cents, "cost_cents", minimum=0, maximum=100_000_000)
    cpd_minutes = validation.require_int(cpd_minutes, "cpd_minutes", minimum=0, maximum=100_000)
    location = validation.optional_text(location, "location")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM training_courses WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"training course {code} already exists")
        course_id = helpers.insert_fields(
            conn,
            "training_courses",
            code=code,
            title=title,
            provider=provider,
            starts_on=starts.isoformat(),
            ends_on=ends.isoformat(),
            capacity=capacity,
            cost_cents=cost_cents,
            cpd_minutes=cpd_minutes,
            location=location,
            note=note,
        )
        return audited(
            conn, actor, "training.course_add", "training_courses", course_id, course_detail, code
        )


def transition_course(
    store: Store, actor: str, course_id: int, *, to_status: str, note: str = ""
) -> Record:
    actor, to_status, note = helpers.actor_choice_note(
        actor, to_status, "status", COURSE_STATUSES, note
    )
    with store.write() as conn:
        course = helpers.get_row(conn, "training_courses", course_id)
        current = str(course["status"])
        if current == to_status:
            raise StateError(f"course {course_id} is already {to_status}")
        allowed = {
            "draft": ("open", "cancelled"),
            "open": ("cancelled", "completed"),
            "cancelled": (),
            "completed": (),
        }[current]
        if to_status not in allowed:
            raise StateError(f"course {course_id} cannot move from {current} to {to_status}")
        if to_status == "cancelled":
            validation.require_present(note, "cancelling a course requires a note")
            attended = conn.execute(
                "SELECT COUNT(*) FROM course_bookings WHERE course_id = ? AND status = 'attended'",
                (course_id,),
            ).fetchone()[0]
            if attended:
                raise RuleError("a course with recorded attendance cannot be cancelled")
            for booking in conn.execute(
                "SELECT * FROM course_bookings WHERE course_id=?"
                " AND status IN ('booked','waitlisted')",
                (course_id,),
            ).fetchall():
                history.remember(conn, "course_bookings", booking)
            conn.execute(
                "UPDATE course_bookings SET status = 'cancelled', cancel_reason = ?,"
                " decided_on = ?, updated_at = ?"
                " WHERE course_id = ? AND status IN ('booked', 'waitlisted')",
                (note, date.today().isoformat(), helpers.now_iso(), course_id),
            )
        if to_status == "completed":
            validation.require_not_future(date.fromisoformat(str(course["starts_on"])), "starts_on")
            unresolved = conn.execute(
                "SELECT COUNT(*) FROM course_bookings"
                " WHERE course_id = ? AND status IN ('booked', 'waitlisted')",
                (course_id,),
            ).fetchone()[0]
            if unresolved:
                raise RuleError(
                    f"course {course['code']} still has {unresolved} unresolved booking(s);"
                    " mark attendance or cancel them first"
                )
        if to_status != "open" or course["created_at"][:10] < validation.today().isoformat():
            history.remember(conn, "training_courses", course)
        helpers.update_fields(
            conn, "training_courses", course_id, status=to_status, note=note or str(course["note"])
        )
        return audited(
            conn,
            actor,
            "training.course_transition",
            "training_courses",
            course_id,
            course_detail,
            to_status,
        )


def book_course(
    store: Store,
    actor: str,
    *,
    course_id: int,
    staff_id: int,
    booked_on: object = None,
    note: str = "",
) -> Record:
    actor, day, note = helpers.actor_day_note(actor, booked_on, "booked_on", note)
    validation.require_not_future(day, "booked_on")
    with store.write() as conn:
        course = helpers.get_row(conn, "training_courses", course_id)
        if course["status"] != "open":
            raise StateError(f"course {course_id} is {course['status']}; bookings need open")
        helpers.active_staff(conn, staff_id)
        live = conn.execute(
            "SELECT id, status FROM course_bookings WHERE course_id = ? AND staff_id = ?"
            " AND status IN ('booked', 'waitlisted', 'attended')",
            (course_id, staff_id),
        ).fetchone()
        if live:
            raise RuleError(
                f"staff {staff_id} already has a {live['status']} booking on {course['code']}"
            )
        # Refuse double-booking the same staff member on overlapping courses.
        clash = conn.execute(
            "SELECT c.code FROM course_bookings b JOIN training_courses c ON c.id = b.course_id"
            " WHERE b.staff_id = ? AND b.status = 'booked' AND c.id != ?"
            " AND c.starts_on <= ? AND c.ends_on >= ? LIMIT 1",
            (staff_id, course_id, str(course["ends_on"]), str(course["starts_on"])),
        ).fetchone()
        if clash:
            raise RuleError(
                f"staff {staff_id} is already booked on overlapping course {clash['code']}"
            )
        taken = conn.execute(
            "SELECT COUNT(*) FROM course_bookings WHERE course_id = ? AND status = 'booked'",
            (course_id,),
        ).fetchone()[0]
        status = "booked" if int(taken) < int(course["capacity"]) else "waitlisted"
        booking_id = helpers.insert_fields(
            conn,
            "course_bookings",
            course_id=course_id,
            staff_id=staff_id,
            status=status,
            booked_on=day.isoformat(),
            note=note,
        )
        helpers.audit(conn, actor, "training.book", "course_bookings", booking_id, status)
        detail = course_detail(conn, course_id)
        detail["booking_id"] = booking_id
        detail["booking_status"] = status
        return detail


def _promote_waitlist(conn: Conn, actor: str, course_id: int, day: date) -> int | None:
    course = helpers.get_row(conn, "training_courses", course_id)
    taken = conn.execute(
        "SELECT COUNT(*) FROM course_bookings WHERE course_id = ? AND status = 'booked'",
        (course_id,),
    ).fetchone()[0]
    if int(taken) >= int(course["capacity"]):
        return None
    nxt = conn.execute(
        "SELECT * FROM course_bookings WHERE course_id = ? AND status = 'waitlisted'"
        " ORDER BY booked_on, id LIMIT 1",
        (course_id,),
    ).fetchone()
    if nxt is None:
        return None
    history.remember(conn, "course_bookings", nxt, day)
    helpers.update_fields(conn, "course_bookings", int(nxt["id"]), status="booked")
    helpers.audit(conn, actor, "training.promote", "course_bookings", int(nxt["id"]), "booked")
    return int(nxt["id"])


def cancel_booking(
    store: Store, actor: str, booking_id: int, *, reason: str, on: object = None
) -> Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        booking = helpers.get_row(conn, "course_bookings", booking_id)
        if booking["status"] not in LIVE_BOOKINGS:
            raise StateError(f"booking {booking_id} is {booking['status']}; cannot cancel")
        was_booked = booking["status"] == "booked"
        history.remember(conn, "course_bookings", booking, day)
        helpers.update_fields(
            conn,
            "course_bookings",
            booking_id,
            status="cancelled",
            cancel_reason=reason,
            decided_on=day.isoformat(),
        )
        helpers.audit(conn, actor, "training.cancel", "course_bookings", booking_id, "")
        promoted = (
            _promote_waitlist(conn, actor, int(booking["course_id"]), day) if was_booked else None
        )
        detail = course_detail(conn, int(booking["course_id"]))
        detail["promoted_booking_id"] = promoted
        return detail


def mark_attendance(
    store: Store, actor: str, booking_id: int, *, outcome: str, on: object = None
) -> Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", ("attended", "no_show"))
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        booking = helpers.get_row(conn, "course_bookings", booking_id)
        if booking["status"] != "booked":
            raise StateError(
                f"booking {booking_id} is {booking['status']}; only booked places resolve"
            )
        course = helpers.get_row(conn, "training_courses", int(booking["course_id"]))
        if day < date.fromisoformat(str(course["starts_on"])):
            raise RuleError(
                f"course {course['code']} starts {course['starts_on']}; attendance is not due yet"
            )
        history.remember(conn, "course_bookings", booking, day)
        helpers.update_fields(
            conn, "course_bookings", booking_id, status=outcome, decided_on=day.isoformat()
        )
        helpers.audit(conn, actor, "training.attendance", "course_bookings", booking_id, outcome)
        return course_detail(conn, int(booking["course_id"]))


list_courses = listing.detail_lister(
    "training_courses|starts_on, code|status:str? staff_id:int?",
    course_detail,
    (
        ("choice", "status", "status", COURSE_STATUSES),
        (
            "parent_clause",
            "id IN (SELECT course_id FROM course_bookings WHERE staff_id = ?"
            " AND status IN ('booked', 'waitlisted', 'attended'))",
            "staff_id",
            "staff",
        ),
    ),
)


def _training_report_body(store: Store, day: date) -> Record:
    courses = [
        course_detail(store.conn, row[0], as_of=day)
        for row in store.conn.execute("SELECT id FROM training_courses ORDER BY starts_on, code")
    ]
    entries = helpers.project_all(
        courses,
        "course_id=id code title provider starts_on ends_on status capacity "
        "booked=booked_count waitlisted=waitlisted_count attended=attended_count "
        "no_shows=no_show_count places_left fill_rate committed_cost_cents",
    )
    upcoming = [
        e for e in entries if e["status"] == "open" and str(e["starts_on"]) >= day.isoformat()
    ]
    past_unresolved = [
        e
        for e in entries
        if e["status"] == "open"
        and str(e["ends_on"]) < day.isoformat()
        and (int(e["booked"]) or int(e["waitlisted"]))
    ]
    resolved = sum(int(e["attended"]) + int(e["no_shows"]) for e in entries)
    return {
        "as_of": day.isoformat(),
        "courses": entries,
        "upcoming_open": upcoming,
        "past_unresolved": past_unresolved,
        "waitlisted": [e for e in entries if int(e["waitlisted"]) > 0],
        "totals": {
            "courses": len(entries),
            "open": sum(1 for e in entries if e["status"] == "open"),
            "upcoming_open": len(upcoming),
            "booked": sum(int(e["booked"]) for e in entries),
            "waitlisted": sum(int(e["waitlisted"]) for e in entries),
            "attended": sum(int(e["attended"]) for e in entries),
            "no_shows": sum(int(e["no_shows"]) for e in entries),
            "no_show_rate": (
                round(sum(int(e["no_shows"]) for e in entries) / resolved, 3) if resolved else None
            ),
            "committed_cost_cents": sum(int(e["committed_cost_cents"]) for e in entries),
            "past_unresolved": len(past_unresolved),
        },
    }


training_report = listing.report_maker(_training_report_body)
