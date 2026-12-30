"""Rooms: capacity, double-booking refusal, availability, report."""

import pytest

from casebridge import premises, rooms
from casebridge.errors import ConflictError, RuleError, StateError, ValidationError
from tests.conftest import ACTOR


@pytest.fixture()
def hub(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Main office", step_free=True)
    small = rooms.add_room(
        store,
        ACTOR,
        premises_id=site["id"],
        code="r1",
        name="Interview 1",
        capacity=3,
        step_free=True,
        confidential=True,
    )
    big = rooms.add_room(
        store,
        ACTOR,
        premises_id=site["id"],
        code="R2",
        name="Training room",
        capacity=12,
        hearing_loop=True,
    )
    return {**clinic, "site": site, "small": small, "big": big}


def book(
    hub, room=None, starts="2027-01-10T10:00:00+00:00", ends="2027-01-10T11:00:00+00:00", **kw
):
    kw.setdefault("min_booking_minutes", 15)
    kw.setdefault("max_booking_minutes", 720)
    return rooms.book_room(
        hub["store"],
        ACTOR,
        room_id=(room or hub["small"])["id"],
        title="Client meeting",
        starts_at=starts,
        ends_at=ends,
        booked_by_staff_id=hub["attorney"]["id"],
        **kw,
    )


def test_room_codes_unique_per_premises(hub):
    with pytest.raises(RuleError, match="already has room R1"):
        rooms.add_room(hub["store"], ACTOR, premises_id=hub["site"]["id"], code="R1", name="Dup")
    other = premises.add_premises(hub["store"], ACTOR, name="Annex")
    room = rooms.add_room(hub["store"], ACTOR, premises_id=other["id"], code="R1", name="Annex 1")
    assert room["code"] == "R1" and room["confidential"] is False


def test_booking_capacity_and_duration_guards(hub):
    with pytest.raises(RuleError, match="seats 3"):
        book(hub, attendees=4)
    with pytest.raises(ValidationError, match="at least 15"):
        book(hub, ends="2027-01-10T10:10:00+00:00")
    with pytest.raises(ValidationError, match="at most 720"):
        book(hub, ends="2027-01-10T23:00:00+00:00")
    with pytest.raises(ValidationError, match="timezone"):
        book(hub, starts="2027-01-10T10:00:00")


def test_booking_duration_limits_are_clinic_choice(hub):
    # No clinic limits stated: refused naming the field, never the
    # invented 15/720.
    with pytest.raises((TypeError, ValidationError), match="min_booking_minutes"):
        rooms.book_room(
            hub["store"],
            ACTOR,
            room_id=hub["small"]["id"],
            title="No limits stated",
            starts_at="2027-01-10T10:00:00+00:00",
            ends_at="2027-01-10T10:10:00+00:00",
            booked_by_staff_id=hub["attorney"]["id"],
        )
    # Clinic min 10: a 10-minute booking is fine.
    short = book(
        hub, ends="2027-01-10T10:10:00+00:00", min_booking_minutes=10, max_booking_minutes=600
    )
    assert short["duration_minutes"] == 10
    # Clinic min 15 refuses the same length naming its own limit.
    with pytest.raises(ValidationError, match="at least 15"):
        book(
            hub,
            starts="2027-01-10T12:00:00+00:00",
            ends="2027-01-10T12:10:00+00:00",
            min_booking_minutes=15,
            max_booking_minutes=600,
        )
    # Clinic max 600 refuses 13 hours; max 780 allows it.
    with pytest.raises(ValidationError, match="at most 600"):
        book(
            hub,
            room=hub["big"],
            starts="2027-01-12T08:00:00+00:00",
            ends="2027-01-12T21:00:00+00:00",
            min_booking_minutes=10,
            max_booking_minutes=600,
        )
    long = book(
        hub,
        room=hub["big"],
        starts="2027-01-12T08:00:00+00:00",
        ends="2027-01-12T21:00:00+00:00",
        min_booking_minutes=10,
        max_booking_minutes=780,
    )
    assert long["duration_minutes"] == 780
    # Invalid limits refused naming the field.
    for bad in (
        {"min_booking_minutes": 0, "max_booking_minutes": 600},
        {"min_booking_minutes": True, "max_booking_minutes": 600},
        {"min_booking_minutes": "10", "max_booking_minutes": 600},
        {"min_booking_minutes": 60, "max_booking_minutes": 30},
    ):
        with pytest.raises(ValidationError, match="booking_minutes"):
            book(hub, starts="2027-01-13T10:00:00+00:00", ends="2027-01-13T11:00:00+00:00", **bad)


def test_double_booking_refused_but_adjacent_ok(hub):
    book(hub)
    with pytest.raises(ConflictError, match="already booked"):
        book(hub, starts="2027-01-10T10:30:00+00:00", ends="2027-01-10T11:30:00+00:00")
    adjacent = book(hub, starts="2027-01-10T11:00:00+00:00", ends="2027-01-10T12:00:00+00:00")
    assert adjacent["duration_minutes"] == 60
    # A cancelled booking frees the slot.
    rooms.cancel_booking(hub["store"], ACTOR, adjacent["id"], reason="client rescheduled")
    rebooked = book(hub, starts="2027-01-10T11:00:00+00:00", ends="2027-01-10T12:00:00+00:00")
    assert rebooked["status"] == "booked"
    with pytest.raises(StateError, match="cannot cancel"):
        rooms.cancel_booking(hub["store"], ACTOR, adjacent["id"], reason="again")


def test_availability_filters_features_and_clashes(hub):
    book(hub)
    free = rooms.find_available(
        hub["store"],
        starts_at="2027-01-10T10:00:00+00:00",
        ends_at="2027-01-10T11:00:00+00:00",
        attendees=2,
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    assert [r["code"] for r in free] == ["R2"]
    confidential = rooms.find_available(
        hub["store"],
        starts_at="2027-01-10T13:00:00+00:00",
        ends_at="2027-01-10T14:00:00+00:00",
        attendees=2,
        confidential=True,
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    assert [r["code"] for r in confidential] == ["R1"]
    # Smallest sufficient room first.
    both = rooms.find_available(
        hub["store"],
        starts_at="2027-01-11T10:00:00+00:00",
        ends_at="2027-01-11T11:00:00+00:00",
        attendees=2,
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    assert [r["code"] for r in both] == ["R1", "R2"]


def test_series_is_atomic(hub):
    book(hub, starts="2027-01-17T10:00:00+00:00", ends="2027-01-17T11:00:00+00:00")
    with pytest.raises(ConflictError, match="nothing booked"):
        rooms.book_series(
            hub["store"],
            ACTOR,
            room_id=hub["small"]["id"],
            title="Team huddle",
            first_starts_at="2027-01-10T10:00:00+00:00",
            first_ends_at="2027-01-10T11:00:00+00:00",
            occurrences=3,
            booked_by_staff_id=hub["attorney"]["id"],
            kind="staff_meeting",
            min_booking_minutes=15,
            max_booking_minutes=720,
        )
    assert rooms.list_bookings(hub["store"], room_id=hub["small"]["id"]).__len__() == 1
    series = rooms.book_series(
        hub["store"],
        ACTOR,
        room_id=hub["big"]["id"],
        title="Training",
        first_starts_at="2027-01-10T10:00:00+00:00",
        first_ends_at="2027-01-10T12:00:00+00:00",
        occurrences=4,
        booked_by_staff_id=hub["attorney"]["id"],
        kind="training",
        attendees=8,
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    assert series["occurrences"] == 4
    assert series["last_starts_at"].startswith("2027-01-31")


def test_close_room_blocked_by_future_bookings(hub):
    booking = book(hub, starts="2999-01-10T10:00:00+00:00", ends="2999-01-10T11:00:00+00:00")
    with pytest.raises(RuleError, match="future booking"):
        rooms.transition_room(
            hub["store"], ACTOR, hub["small"]["id"], to_status="closed", note="refit"
        )
    rooms.cancel_booking(hub["store"], ACTOR, booking["id"], reason="room closing")
    closed = rooms.transition_room(
        hub["store"], ACTOR, hub["small"]["id"], to_status="closed", note="refit"
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError, match="closed"):
        book(hub)


def test_report_flags_non_confidential_client_meetings_and_no_shows(hub):
    exposed = book(
        hub,
        room=hub["big"],
        starts="2027-02-01T10:00:00+00:00",
        ends="2027-02-01T11:00:00+00:00",
        attendees=2,
    )
    done = book(hub, starts="2027-01-05T10:00:00+00:00", ends="2027-01-05T11:30:00+00:00")
    rooms.resolve_booking(hub["store"], ACTOR, done["id"], outcome="no_show")
    report = rooms.rooms_report(hub["store"], as_of="2027-01-10", days=30)
    assert report["totals"]["no_shows_in_window"] == 1
    assert report["totals"]["booked_minutes_in_window"] == 0  # no-show holds no minutes
    flagged = rooms.rooms_report(hub["store"], as_of="2027-01-20", days=30)
    assert [e["id"] for e in flagged["non_confidential_client_meetings"]] == [exposed["id"]]
    assert flagged["totals"]["rooms"] == 2
