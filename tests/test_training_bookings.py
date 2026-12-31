"""External training courses, waitlist promotion and attendance."""

import pytest

from casebridge import intakes, training_bookings
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def _course(clinic, capacity=1, starts_on="2027-01-10", ends_on="2027-01-11"):
    course = training_bookings.add_course(
        clinic["store"],
        ACTOR,
        code="ADV-1",
        title="Advocacy skills",
        provider="Training Co",
        starts_on=starts_on,
        ends_on=ends_on,
        capacity=capacity,
        cost_cents=15_000,
        cpd_minutes=600,
    )
    return training_bookings.transition_course(
        clinic["store"], ACTOR, course["id"], to_status="open"
    )


def test_waitlist_promotion_on_cancel(clinic):
    course = _course(clinic)
    store = clinic["store"]
    first = training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on="2026-12-20",
    )
    assert first["booking_status"] == "booked"
    second = training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["supervisor"]["id"],
        booked_on="2026-12-21",
    )
    assert second["booking_status"] == "waitlisted"
    with pytest.raises(RuleError):
        training_bookings.book_course(
            store, ACTOR, course_id=course["id"], staff_id=clinic["attorney"]["id"]
        )
    detail = training_bookings.cancel_booking(
        store, ACTOR, first["booking_id"], reason="Court clash", on="2026-12-22"
    )
    assert detail["promoted_booking_id"] == second["booking_id"]
    assert detail["booked_count"] == 1
    assert detail["waitlisted_count"] == 0


def test_attendance_and_completion_gates(clinic):
    # Attendance is a happened step, so this scenario runs on past
    # dates; the assertions are unchanged.
    course = _course(clinic, capacity=2, starts_on="2026-12-10", ends_on="2026-12-11")
    store = clinic["store"]
    booking = training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on="2026-12-01",
    )
    with pytest.raises(RuleError):
        training_bookings.mark_attendance(
            store, ACTOR, booking["booking_id"], outcome="attended", on="2026-12-09"
        )
    with pytest.raises(RuleError):
        training_bookings.transition_course(store, ACTOR, course["id"], to_status="completed")
    training_bookings.mark_attendance(
        store, ACTOR, booking["booking_id"], outcome="attended", on="2026-12-11"
    )
    detail = training_bookings.transition_course(store, ACTOR, course["id"], to_status="completed")
    assert detail["attended_count"] == 1
    assert detail["committed_cost_cents"] == 15_000
    with pytest.raises(StateError):
        training_bookings.transition_course(
            store, ACTOR, course["id"], to_status="cancelled", note="Too late"
        )
    report = training_bookings.training_report(store, as_of="2026-12-12")
    assert report["totals"]["attended"] == 1
    assert report["totals"]["no_show_rate"] == 0.0
    before = training_bookings.training_report(store, as_of="2026-11-30")
    assert before["totals"]["committed_cost_cents"] == 0
    booked = training_bookings.training_report(store, as_of="2026-12-10")
    assert booked["totals"]["booked"] == 1 and booked["totals"]["attended"] == 0


def test_overlapping_course_refused(clinic):
    course = _course(clinic, capacity=5)
    store = clinic["store"]
    other = training_bookings.add_course(
        store,
        ACTOR,
        code="ADV-2",
        title="Overlap",
        starts_on="2027-01-11",
        ends_on="2027-01-12",
        capacity=5,
    )
    training_bookings.transition_course(store, ACTOR, other["id"], to_status="open")
    training_bookings.book_course(
        store,
        ACTOR,
        course_id=course["id"],
        staff_id=clinic["attorney"]["id"],
        booked_on="2026-12-20",
    )
    with pytest.raises(RuleError):
        training_bookings.book_course(
            store, ACTOR, course_id=other["id"], staff_id=clinic["attorney"]["id"]
        )
    extra = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    assert training_bookings.list_courses(store, staff_id=extra["id"]) == []
