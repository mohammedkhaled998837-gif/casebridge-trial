"""Room listings, availability search and utilisation report."""

from datetime import date, datetime, timedelta

from . import helpers, listing, validation
from .entries import Record
from .rooms import BOOKING_STATUSES, ROOM_STATUSES, _clash, _window, booking_detail, room_detail
from .store import Store

list_rooms = listing.detail_lister(
    "rooms|premises_id, code|premises_id:int? status:str? as_of:object",
    room_detail,
    ("choice:status;day;parent:premises_id:premises", ROOM_STATUSES),
)


list_bookings = listing.detail_lister(
    "room_bookings|starts_at, id|room_id:int? staff_id:int? status:str? on:object",
    booking_detail,
    (
        "choice:status;parent:room_id:rooms;"
        "parent:booked_by_staff_id:staff_id:staff;"
        "clause_date:on:substr(starts_at, 1, 10) = ?",
        BOOKING_STATUSES,
    ),
)


def find_available(
    store: Store,
    *,
    starts_at: object,
    ends_at: object,
    min_booking_minutes: int,
    max_booking_minutes: int,
    attendees: int = 2,
    step_free: bool = False,
    hearing_loop: bool = False,
    confidential: bool = False,
    premises_id: int | None = None,
) -> list[Record]:
    starts, ends = _window(starts_at, ends_at, min_booking_minutes, max_booking_minutes)
    attendees = validation.require_int(attendees, "attendees", minimum=1, maximum=500)
    rooms = list_rooms(store, premises_id=premises_id, status="active")
    available = []
    for room in rooms:
        if int(room["capacity"]) < attendees:
            continue
        if step_free and not room["step_free"]:
            continue
        if hearing_loop and not room["hearing_loop"]:
            continue
        if confidential and not room["confidential"]:
            continue
        if _clash(store.conn, int(room["id"]), starts, ends) is not None:
            continue
        available.append({k: v for k, v in room.items() if k != "bookings"})
    # Smallest sufficient room first, so big rooms stay free for groups.
    available.sort(key=lambda r: (int(r["capacity"]), str(r["code"])))
    return available


def rooms_report(store: Store, *, as_of: object = None, days: int = 30) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    days = validation.require_int(days, "days", minimum=1, maximum=366)
    since = (day - timedelta(days=days - 1)).isoformat()
    rooms = list_rooms(store, as_of=day)
    entries = []
    for room in rooms:
        recent = [
            b for b in room["bookings"] if since <= str(b["starts_at"])[:10] <= day.isoformat()
        ]
        held = [b for b in recent if b["status"] in ("completed", "booked")]
        minutes = sum(
            int(
                (
                    datetime.fromisoformat(str(b["ends_at"]))
                    - datetime.fromisoformat(str(b["starts_at"]))
                ).total_seconds()
                // 60
            )
            for b in held
        )
        resolved = [b for b in recent if b["status"] in ("completed", "no_show")]
        entries.append(
            {
                "room_id": room["id"],
                "code": room["code"],
                "name": room["name"],
                "premises_name": room["premises_name"],
                "status": room["status"],
                "capacity": room["capacity"],
                "bookings_in_window": len(recent),
                "booked_minutes_in_window": minutes,
                "no_shows_in_window": sum(1 for b in recent if b["status"] == "no_show"),
                "no_show_rate": (
                    round(sum(1 for b in resolved if b["status"] == "no_show") / len(resolved), 3)
                    if resolved
                    else None
                ),
                "upcoming_bookings": room["upcoming_bookings"],
                "next_booking_at": room["next_booking_at"],
            }
        )
    # Client meetings booked into rooms not marked confidential.
    exposed = helpers.rows_dict(
        store.conn.execute(
            "SELECT b.id, b.starts_at, r.code AS room_code FROM room_bookings b"
            " JOIN rooms r ON r.id = b.room_id"
            " WHERE b.kind = 'client_meeting' AND b.status = 'booked'"
            " AND r.confidential = 0 AND substr(b.starts_at, 1, 10) >= ?"
            " ORDER BY b.starts_at",
            (day.isoformat(),),
        ).fetchall()
    )
    active = [e for e in entries if e["status"] == "active"]
    return {
        "as_of": day.isoformat(),
        "window_days": days,
        "rooms": entries,
        "non_confidential_client_meetings": exposed,
        "idle_rooms": [e for e in active if e["bookings_in_window"] == 0],
        "totals": {
            "rooms": len(entries),
            "active": len(active),
            "bookings_in_window": sum(int(e["bookings_in_window"]) for e in entries),
            "booked_minutes_in_window": sum(int(e["booked_minutes_in_window"]) for e in entries),
            "no_shows_in_window": sum(int(e["no_shows_in_window"]) for e in entries),
            "non_confidential_client_meetings": len(exposed),
            "idle_rooms": sum(1 for e in active if e["bookings_in_window"] == 0),
        },
    }
