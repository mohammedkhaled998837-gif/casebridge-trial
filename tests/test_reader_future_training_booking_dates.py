"""Future-dated training booking movements are refused by name.

Hand calculation: a one-place course at 15000 cents that started
yesterday. Booking it with a date 17 days ahead, marking attendance
17 days ahead, or cancelling a place 17 days ahead (which promotes
the waitlisted colleague today) would all record steps that have not
happened, and completing a course that starts in 30 days would close
it today. Every future movement below must instead be refused with
zero recording; the same movements today record exactly once, so
committed cost stays 15000 (one place, not two).
"""

from datetime import date, timedelta

import pytest

from casebridge import training_bookings
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _open_course(store, code, starts, ends, capacity=1, cost_cents=15_000):
    course = training_bookings.add_course(
        store,
        ACTOR,
        code=code,
        title="Advocacy skills",
        starts_on=starts.isoformat(),
        ends_on=ends.isoformat(),
        capacity=capacity,
        cost_cents=cost_cents,
    )
    return training_bookings.transition_course(store, ACTOR, course["id"], to_status="open")


def test_future_training_booking_movements_refused(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    course = _open_course(store, "ADV-1", today - timedelta(days=1), today)
    with pytest.raises(ValidationError, match="booked_on cannot be in the future"):
        training_bookings.book_course(
            store,
            ACTOR,
            course_id=course["id"],
            staff_id=clinic["attorney"]["id"],
            booked_on=future,
        )
    detail = training_bookings.list_courses(store)[0]
    assert detail["booked_count"] == 0
    assert detail["committed_cost_cents"] == 0

    booking = training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on=today.isoformat(),
    )
    assert booking["booking_status"] == "booked"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        training_bookings.mark_attendance(
            store, ACTOR, booking["booking_id"], outcome="attended", on=future
        )
    detail = training_bookings.list_courses(store)[0]
    assert detail["attended_count"] == 0
    assert detail["booked_count"] == 1

    attended = training_bookings.mark_attendance(
        store, ACTOR, booking["booking_id"], outcome="attended", on=today.isoformat()
    )
    assert attended["attended_count"] == 1
    assert attended["committed_cost_cents"] == 15_000
    completed = training_bookings.transition_course(
        store, ACTOR, course["id"], to_status="completed"
    )
    assert completed["status"] == "completed"

    # A future-dated cancellation must not promote the waitlist today.
    later = _open_course(store, "ADV-2", today + timedelta(days=30), today + timedelta(days=31))
    first = training_bookings.book_course(
        store,
        ACTOR,
        course_id=later["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on=today.isoformat(),
    )
    second = training_bookings.book_course(
        store,
        ACTOR,
        course_id=later["id"],
        staff_id=clinic["supervisor"]["id"],
        booked_on=today.isoformat(),
    )
    assert (first["booking_status"], second["booking_status"]) == ("booked", "waitlisted")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        training_bookings.cancel_booking(
            store, ACTOR, first["booking_id"], reason="Court clash", on=future
        )
    detail = [c for c in training_bookings.list_courses(store) if c["id"] == later["id"]][0]
    assert detail["booked_count"] == 1
    assert detail["waitlisted_count"] == 1
    assert detail["cancelled_count"] == 0

    cancelled = training_bookings.cancel_booking(
        store, ACTOR, first["booking_id"], reason="Court clash", on=today.isoformat()
    )
    assert cancelled["promoted_booking_id"] == second["booking_id"]
    assert cancelled["booked_count"] == 1
    assert cancelled["waitlisted_count"] == 0

    # Completing a course that has not started is refused by name;
    # cancelling that future course is a plan change and stays allowed.
    with pytest.raises(ValidationError, match="starts_on cannot be in the future"):
        training_bookings.transition_course(store, ACTOR, later["id"], to_status="completed")
    detail = [c for c in training_bookings.list_courses(store) if c["id"] == later["id"]][0]
    assert detail["status"] == "open"
