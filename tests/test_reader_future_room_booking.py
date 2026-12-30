"""Future room bookings cannot be resolved before they happen.

Hand calculation: two bookings start 17 days ahead, lasting 90 and
60 minutes. Refusing both outcomes records nothing: both stay
booked, today's 30-day report has 0 bookings, 0 booked minutes and
0 no-shows, and the room still shows 2 upcoming bookings. Cancelling
one future booking is a plan change and succeeds. A 90-minute
booking yesterday then completes and a 60-minute booking two days
ago is a no-show, so today's report has 2 bookings in the window,
90 booked minutes (the no-show holds none), 1 no-show and a
no-show rate of 1/2 = 0.5.
"""

from datetime import datetime, timedelta, timezone

import pytest

from casebridge import premises, rooms
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _at(days, hour):
    moment = datetime.now(timezone.utc) + timedelta(days=days)
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0)


def test_future_room_booking_cannot_be_completed_or_no_show(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Main office", step_free=True)
    room = rooms.add_room(
        store,
        ACTOR,
        premises_id=site["id"],
        code="R1",
        name="Interview 1",
        capacity=3,
        confidential=True,
    )

    def book(start, minutes):
        return rooms.book_room(
            store,
            ACTOR,
            room_id=room["id"],
            title="Client meeting",
            starts_at=start.isoformat(),
            ends_at=(start + timedelta(minutes=minutes)).isoformat(),
            booked_by_staff_id=clinic["attorney"]["id"],
            min_booking_minutes=15,
            max_booking_minutes=720,
            attendees=2,
        )

    future_done = book(_at(17, 10), 90)
    future_no_show = book(_at(17, 12), 60)
    for booking, outcome in ((future_done, "completed"), (future_no_show, "no_show")):
        with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
            rooms.resolve_booking(store, ACTOR, booking["id"], outcome=outcome)

    listed = rooms.list_bookings(store, room_id=room["id"])
    assert [booking["status"] for booking in listed] == ["booked", "booked"]
    detail = rooms.list_rooms(store)[0]
    assert detail["upcoming_bookings"] == 2
    assert detail["no_shows"] == 0
    report = rooms.rooms_report(store, days=30)
    assert report["totals"]["bookings_in_window"] == 0
    assert report["totals"]["booked_minutes_in_window"] == 0
    assert report["totals"]["no_shows_in_window"] == 0

    cancelled = rooms.cancel_booking(
        store, ACTOR, future_no_show["id"], reason="client rescheduled"
    )
    assert cancelled["status"] == "cancelled"

    past_done = book(_at(-1, 10), 90)
    past_no_show = book(_at(-2, 10), 60)
    assert (
        rooms.resolve_booking(store, ACTOR, past_done["id"], outcome="completed")["status"]
        == "completed"
    )
    assert (
        rooms.resolve_booking(store, ACTOR, past_no_show["id"], outcome="no_show")["status"]
        == "no_show"
    )
    report = rooms.rooms_report(store, days=30)
    assert report["totals"]["bookings_in_window"] == 2
    assert report["totals"]["booked_minutes_in_window"] == 90
    assert report["totals"]["no_shows_in_window"] == 1
    assert report["rooms"][0]["no_show_rate"] == 0.5
