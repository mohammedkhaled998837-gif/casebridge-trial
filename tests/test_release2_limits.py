"""Release worker 2: five invented limits become clinic choices."""

import pytest

from casebridge import interpreter_bookings, lone_working, rota, timesheets
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR


def test_interpreter_booking_limit_is_clinic_choice(clinic):
    agency = interpreter_bookings.add_agency(
        clinic["store"], ACTOR, code="AG2", name="Agency", languages="ar"
    )
    kw = dict(
        agency_id=agency["id"],
        language="ar",
        requested_by_staff_id=clinic["attorney"]["id"],
        starts_at="2026-12-02T09:00:00+00:00",
        ends_at="2026-12-02T22:00:00+00:00",  # 13 hours by hand
    )
    with pytest.raises(ValidationError, match="max_booking_hours=12"):
        interpreter_bookings.request_booking(clinic["store"], ACTOR, max_booking_hours=12, **kw)
    booking = interpreter_bookings.request_booking(
        clinic["store"], ACTOR, max_booking_hours=13, **kw
    )
    assert booking["duration_minutes"] == 780


def test_lone_work_limit_is_clinic_choice(clinic):
    kw = dict(
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        location_detail="visit",
        starts_at="2026-12-02T09:00:00+00:00",
        expected_back_at="2026-12-03T02:00:00+00:00",  # 17 hours
    )
    with pytest.raises(ValidationError, match="max_session_hours=16"):
        lone_working.plan_session(clinic["store"], ACTOR, max_session_hours=16, **kw)
    session = lone_working.plan_session(clinic["store"], ACTOR, max_session_hours=17, **kw)
    assert session["status"] == "planned"


def test_rota_period_and_shift_limits_are_clinic_choices(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="max_period_days=30"):
        rota.add_period(
            store,
            ACTOR,
            code="LONG",
            title="Long",
            starts_on="2026-01-01",
            ends_on="2026-02-15",  # 46 days
            max_period_days=30,
        )
    period = rota.add_period(
        store,
        ACTOR,
        code="LONG",
        title="Long",
        starts_on="2026-01-01",
        ends_on="2026-02-15",
        max_period_days=46,
    )
    assert period["days"] == 46
    kw = dict(
        period_id=period["id"],
        staff_id=clinic["attorney"]["id"],
        shift_date="2026-01-05",
        start_minute=0,
        end_minute=1020,  # 17 hours
    )
    with pytest.raises(ValidationError, match="max_shift_minutes=960"):
        rota.add_shift(store, ACTOR, max_shift_minutes=960, **kw)
    shift = rota.add_shift(store, ACTOR, max_shift_minutes=1020, **kw)
    assert shift["duration_minutes"] == 1020


def test_timesheet_day_and_week_limits_are_clinic_choices(clinic):
    store = clinic["store"]
    sheet = timesheets.create_timesheet(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        week_start_on="2026-01-05",
        contracted_minutes=2250,
        max_week_minutes=4800,
    )
    with pytest.raises(RuleError, match="max_day_minutes=600"):
        timesheets.add_entry(
            store,
            ACTOR,
            timesheet_id=sheet["id"],
            work_date="2026-01-05",
            minutes=601,
            max_day_minutes=600,
            max_week_minutes=4800,
        )
    updated = timesheets.add_entry(
        store,
        ACTOR,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=601,
        max_day_minutes=601,
        max_week_minutes=4800,
    )
    assert updated["total_minutes"] == 601
    with pytest.raises(RuleError, match="max_week_minutes=700"):
        timesheets.add_entry(
            store,
            ACTOR,
            timesheet_id=sheet["id"],
            work_date="2026-01-06",
            minutes=100,
            max_day_minutes=601,
            max_week_minutes=700,
        )
