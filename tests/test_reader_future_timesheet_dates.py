"""Reader: worked minutes and payroll steps cannot be future-dated.

Hand check: a past week with 480 + 450 = 930 recorded minutes
against 900 contracted minutes leaves 30 overtime minutes. An
entry, submission, decision, lock or week copy landing 17+ days
after today must be refused by field name and record nothing, so
payroll cannot freeze minutes nobody has worked yet. Opening an
empty sheet for a future week stays legal: that is a plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import timesheets
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

PAST_WEEK = "2026-12-21"  # a Monday


def _sheet(clinic, week):
    return timesheets.create_timesheet(
        clinic["store"],
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        week_start_on=week,
        max_week_minutes=4800,
        contracted_minutes=900,
    )


def _entry(clinic, sheet_id, work_date, minutes):
    return timesheets.add_entry(
        clinic["store"],
        ACTOR,
        timesheet_id=sheet_id,
        work_date=work_date,
        minutes=minutes,
        max_day_minutes=960,
        max_week_minutes=4800,
    )


def test_future_timesheet_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future_monday = today + timedelta(days=7 - today.weekday() + 14)
    future = (today + timedelta(days=17)).isoformat()

    sheet = _sheet(clinic, PAST_WEEK)
    _entry(clinic, sheet["id"], "2026-12-21", 480)
    detail = _entry(clinic, sheet["id"], "2026-12-22", 450)
    assert detail["total_minutes"] == 930
    assert detail["overtime_minutes"] == 30

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        timesheets.submit_timesheet(store, ACTOR, sheet["id"], on=future)
    submitted = timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-12-28")
    assert submitted["status"] == "submitted"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        timesheets.decide_timesheet(
            store,
            ACTOR,
            sheet["id"],
            decision="approved",
            decided_by_staff_id=clinic["supervisor"]["id"],
            on=future,
        )
    approved = timesheets.decide_timesheet(
        store,
        ACTOR,
        sheet["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on="2026-12-29",
    )
    assert approved["status"] == "approved"
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        timesheets.lock_timesheet(store, ACTOR, sheet["id"], on=future)
    locked = timesheets.lock_timesheet(store, ACTOR, sheet["id"], on="2026-12-30")
    assert locked["status"] == "locked" and locked["total_minutes"] == 930

    planned = _sheet(clinic, future_monday.isoformat())
    assert planned["status"] == "draft" and planned["total_minutes"] == 0
    with pytest.raises(ValidationError, match="work_date cannot be in the future"):
        _entry(clinic, planned["id"], future_monday.isoformat(), 480)
    with pytest.raises(ValidationError, match="work_date cannot be in the future"):
        timesheets.copy_week(
            store,
            ACTOR,
            timesheet_id=planned["id"],
            source_timesheet_id=sheet["id"],
            max_day_minutes=960,
            max_week_minutes=4800,
        )
    after = timesheets.list_timesheets(store, staff_id=clinic["attorney"]["id"])
    planned_after = [row for row in after if row["id"] == planned["id"]][0]
    assert planned_after["total_minutes"] == 0 and planned_after["entries"] == []
