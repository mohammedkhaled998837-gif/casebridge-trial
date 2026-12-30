"""Bookable rooms and room bookings at clinic premises.

Operations only. A room belongs to a premises record and carries its
capacity and access features (step-free, hearing loop, confidential —
suitable for client meetings that must not be overheard). Bookings
are checked against the room's other live bookings so a room is
never double-booked, and against capacity so a group is never booked
into a room that cannot seat it. Booking titles can name clients;
they stay in the database and the audit-free listings here, and
never export as a CSV register.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from typing import cast

from . import entries, helpers, listing, validation
from .errors import ConflictError, RuleError, StateError, ValidationError
from .store import Store

ROOM_STATUSES: tuple[str, ...] = validation.ACTIVE_CLOSED
BOOKING_KINDS = ("client_meeting", "staff_meeting", "training", "clinic_session", "other")
BOOKING_STATUSES: tuple[str, ...] = ("booked", "completed", "no_show", "cancelled")


def _window(
    starts_at: object, ends_at: object, min_booking_minutes: object, max_booking_minutes: object
) -> tuple[datetime, datetime]:
    # Duration limits are the clinic's own choice, stated on every
    # booking; the program invents none of them.
    minimum = validation.require_int(min_booking_minutes, "min_booking_minutes", 1, 10080)
    maximum = validation.require_int(max_booking_minutes, "max_booking_minutes", 1, 10080)
    if maximum < minimum:
        raise ValidationError(
            f"max_booking_minutes must be at least min_booking_minutes ({minimum}); got {maximum}"
        )
    starts = validation.parse_datetime(starts_at, "starts_at").astimezone(timezone.utc)
    ends = validation.parse_datetime(ends_at, "ends_at").astimezone(timezone.utc)
    minutes = (ends - starts).total_seconds() / 60
    if minutes < minimum:
        raise ValidationError(f"a booking must last at least {minimum} minutes")
    if minutes > maximum:
        raise ValidationError(f"a booking must last at most {maximum} minutes")
    return starts, ends


def _clash(
    conn: entries.Conn, room_id: int, starts: datetime, ends: datetime
) -> entries.Row | None:
    row = conn.execute(
        "SELECT * FROM room_bookings WHERE room_id = ? AND status = 'booked'"
        " AND starts_at < ? AND ends_at > ? ORDER BY starts_at LIMIT 1",
        (room_id, ends.isoformat(), starts.isoformat()),
    ).fetchone()
    return cast("entries.Row | None", row)


def _room_flags(conn: entries.Conn, room: entries.Record, day: date, room_id: int) -> None:
    premises = helpers.get_row(conn, "premises", int(room["premises_id"]))
    room["premises_name"] = str(premises["name"])
    for flag in ("step_free", "hearing_loop", "confidential"):
        room[flag] = bool(room[flag])
    bookings = helpers.select_rows(
        conn, "room_bookings WHERE room_id = ? ORDER BY starts_at, id", (room_id,)
    )
    room["bookings"] = bookings
    room["booking_count"] = len(bookings)
    upcoming = [
        b
        for b in bookings
        if b["status"] == "booked" and str(b["starts_at"])[:10] >= day.isoformat()
    ]
    room["upcoming_bookings"] = len(upcoming)
    room["next_booking_at"] = upcoming[0]["starts_at"] if upcoming else None
    room["no_shows"] = sum(1 for b in bookings if b["status"] == "no_show")


room_detail: Callable[..., entries.Record] = listing.detail_maker(
    "rooms", _room_flags, id_name="room_id"
)


def add_room(
    store: Store,
    actor: str,
    *,
    premises_id: int,
    code: str,
    name: str,
    capacity: int = 2,
    step_free: bool = False,
    hearing_loop: bool = False,
    confidential: bool = False,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    name = validation.require_text(name, "name")
    capacity, note = helpers.int_note(capacity, "capacity", 1, 500, note, "note")
    with store.write() as conn:
        premises = helpers.get_row(conn, "premises", premises_id)
        if not premises["active"]:
            raise RuleError(f"premises {premises_id} is inactive; no new rooms")
        if conn.execute(
            "SELECT id FROM rooms WHERE premises_id = ? AND code = ?", (premises_id, code)
        ).fetchone():
            raise RuleError(f"premises {premises_id} already has room {code}")
        room_id = helpers.insert_fields(
            conn,
            "rooms",
            premises_id=premises_id,
            code=code,
            name=name,
            capacity=capacity,
            step_free=1 if step_free else 0,
            hearing_loop=1 if hearing_loop else 0,
            confidential=1 if confidential else 0,
            note=note,
        )
        helpers.audit(conn, actor, "rooms.room_add", "rooms", room_id, code)
        return room_detail(conn, room_id)


def transition_room(
    store: Store, actor: str, room_id: int, *, to_status: str, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    to_status, note = helpers.choice_note(to_status, "status", ROOM_STATUSES, note)
    with store.write() as conn:
        room = helpers.get_row(conn, "rooms", room_id)
        if str(room["status"]) == to_status:
            raise StateError(f"room {room_id} is already {to_status}")
        if to_status == "closed":
            if not note:
                raise ValidationError("closing a room requires a note")
            future = conn.execute(
                "SELECT COUNT(*) FROM room_bookings WHERE room_id = ? AND status = 'booked'"
                " AND starts_at >= ?",
                (room_id, datetime.now(timezone.utc).isoformat()),
            ).fetchone()[0]
            if future:
                raise RuleError(
                    f"room {room_id} still has {future} future booking(s); cancel them first"
                )
        helpers.update_fields(
            conn, "rooms", room_id, status=to_status, note=note or str(room["note"])
        )
        helpers.audit(conn, actor, "rooms.room_transition", "rooms", room_id, to_status)
        return room_detail(conn, room_id)


def _insert_booking(
    conn: entries.Conn,
    actor: str,
    *,
    room: entries.Row,
    title: str,
    kind: str,
    booked_by_staff_id: int,
    matter_id: int | None,
    starts: datetime,
    ends: datetime,
    attendees: int,
    note: str,
) -> int:
    clash = _clash(conn, int(room["id"]), starts, ends)
    if clash is not None:
        raise ConflictError(
            f"room {room['code']} is already booked {clash['starts_at']} to {clash['ends_at']}"
        )
    booking_id = helpers.insert_fields(
        conn,
        "room_bookings",
        room_id=int(room["id"]),
        title=title,
        kind=kind,
        booked_by_staff_id=booked_by_staff_id,
        matter_id=matter_id,
        starts_at=starts.isoformat(),
        ends_at=ends.isoformat(),
        attendees=attendees,
        note=note,
    )
    # Title can name a client: audit carries the kind only.
    helpers.audit(conn, actor, "rooms.booking_add", "room_bookings", booking_id, kind)
    return booking_id


def book_room(
    store: Store,
    actor: str,
    *,
    room_id: int,
    title: str,
    starts_at: object,
    ends_at: object,
    booked_by_staff_id: int,
    min_booking_minutes: int,
    max_booking_minutes: int,
    kind: str = "client_meeting",
    matter_id: int | None = None,
    attendees: int = 2,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    kind, attendees = helpers.choice_int(
        kind, "kind", BOOKING_KINDS, attendees, "attendees", 1, 500
    )
    note = validation.optional_text(note, "note")
    starts, ends = _window(starts_at, ends_at, min_booking_minutes, max_booking_minutes)
    with store.write() as conn:
        room = helpers.get_row(conn, "rooms", room_id)
        helpers.require_status(room, "active", StateError, f"room {room_id} is closed")
        if attendees > int(room["capacity"]):
            raise RuleError(
                f"room {room['code']} seats {room['capacity']}; {attendees} attendees do not fit"
            )
        helpers.active_staff(conn, booked_by_staff_id)
        helpers.check_ref(conn, "matters", matter_id)
        booking_id = _insert_booking(
            conn,
            actor,
            room=room,
            title=title,
            kind=kind,
            booked_by_staff_id=booked_by_staff_id,
            matter_id=matter_id,
            starts=starts,
            ends=ends,
            attendees=attendees,
            note=note,
        )
        return booking_detail(conn, booking_id)


def book_series(
    store: Store,
    actor: str,
    *,
    room_id: int,
    title: str,
    first_starts_at: object,
    first_ends_at: object,
    occurrences: int,
    booked_by_staff_id: int,
    min_booking_minutes: int,
    max_booking_minutes: int,
    kind: str = "staff_meeting",
    attendees: int = 2,
    interval_days: int = 7,
    note: str = "",
) -> entries.Record:
    """Book a repeating series atomically: every occurrence or none."""
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    kind, attendees = helpers.choice_int(
        kind, "kind", BOOKING_KINDS, attendees, "attendees", 1, 500
    )
    occurrences = validation.require_int(occurrences, "occurrences", minimum=2, maximum=52)
    interval_days, note = helpers.int_note(interval_days, "interval_days", 1, 31, note, "note")
    starts, ends = _window(first_starts_at, first_ends_at, min_booking_minutes, max_booking_minutes)
    with store.write() as conn:
        room = helpers.get_row(conn, "rooms", room_id)
        helpers.require_status(room, "active", StateError, f"room {room_id} is closed")
        if attendees > int(room["capacity"]):
            raise RuleError(
                f"room {room['code']} seats {room['capacity']}; {attendees} attendees do not fit"
            )
        helpers.active_staff(conn, booked_by_staff_id)
        windows = [
            (starts + timedelta(days=interval_days * i), ends + timedelta(days=interval_days * i))
            for i in range(occurrences)
        ]
        for win_start, win_end in windows:
            clash = _clash(conn, room_id, win_start, win_end)
            if clash is not None:
                raise ConflictError(
                    f"series occurrence {win_start.isoformat()} clashes with booking"
                    f" {clash['id']} ({clash['starts_at']} to {clash['ends_at']}); nothing booked"
                )
        ids = [
            _insert_booking(
                conn,
                actor,
                room=room,
                title=title,
                kind=kind,
                booked_by_staff_id=booked_by_staff_id,
                matter_id=None,
                starts=win_start,
                ends=win_end,
                attendees=attendees,
                note=note,
            )
            for win_start, win_end in windows
        ]
        return {
            "room_id": room_id,
            "room_code": str(room["code"]),
            "occurrences": len(ids),
            "booking_ids": ids,
            "first_starts_at": windows[0][0].isoformat(),
            "last_starts_at": windows[-1][0].isoformat(),
        }


def booking_detail(conn: entries.Conn, booking_id: int) -> entries.Record:
    booking = helpers.row_dict(helpers.get_row(conn, "room_bookings", booking_id))
    room = helpers.get_row(conn, "rooms", int(booking["room_id"]))
    booking["room_code"] = str(room["code"])
    booking["room_name"] = str(room["name"])
    booking["booked_by_name"] = str(
        helpers.get_row(conn, "staff", int(booking["booked_by_staff_id"]))["name"]
    )
    starts = datetime.fromisoformat(str(booking["starts_at"]))
    ends = datetime.fromisoformat(str(booking["ends_at"]))
    booking["duration_minutes"] = int((ends - starts).total_seconds() // 60)
    return booking


def cancel_booking(store: Store, actor: str, booking_id: int, *, reason: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason")
    with store.write() as conn:
        booking = helpers.get_row(conn, "room_bookings", booking_id)
        helpers.require_status(
            booking,
            "booked",
            StateError,
            f"booking {booking_id} is {booking['status']}; cannot cancel",
        )
        helpers.update_fields(
            conn, "room_bookings", booking_id, status="cancelled", cancel_reason=reason
        )
        helpers.audit(conn, actor, "rooms.booking_cancel", "room_bookings", booking_id, "")
        return booking_detail(conn, booking_id)


def resolve_booking(store: Store, actor: str, booking_id: int, *, outcome: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    outcome = validation.require_choice(outcome, "outcome", ("completed", "no_show"))
    with store.write() as conn:
        booking = helpers.get_row(conn, "room_bookings", booking_id)
        helpers.require_status(
            booking,
            "booked",
            StateError,
            f"booking {booking_id} is {booking['status']}; cannot resolve",
        )
        validation.require_moment_not_future(
            datetime.fromisoformat(str(booking["starts_at"])), "starts_at"
        )
        helpers.update_fields(conn, "room_bookings", booking_id, status=outcome)
        helpers.audit(conn, actor, "rooms.booking_resolve", "room_bookings", booking_id, outcome)
        return booking_detail(conn, booking_id)


from .rooms_report import (  # noqa: E402
    find_available as find_available,
    list_bookings as list_bookings,
    list_rooms as list_rooms,
    rooms_report as rooms_report,
)
