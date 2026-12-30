"""Reader: cleaning steps that already happened cannot be future-dated.

Hand check: one visit scheduled 2026-12-21 completed that day in
75 minutes gives completed=1 and average_actual_minutes=75.0.
Completing it, reporting an issue, or resolving an issue 17 days
after today must be refused by field name and record nothing.
Scheduling a future visit stays legal: that is a plan, but it
cannot be completed before its day arrives.
"""

from datetime import date, timedelta

import pytest

from casebridge import cleaning
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_cleaning_steps_refused_by_name(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    schedule = cleaning.add_schedule(store, ACTOR, code="CLN-FUT", starts_on="2026-12-21")
    visit = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-12-21")

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        cleaning.record_visit_outcome(
            store,
            ACTOR,
            visit["id"],
            outcome="completed",
            completed_on=future,
            actual_minutes=75,
            quality="pass",
        )
    assert cleaning.list_visits(store, schedule_id=schedule["id"])[0]["status"] == "scheduled"

    done = cleaning.record_visit_outcome(
        store,
        ACTOR,
        visit["id"],
        outcome="completed",
        completed_on="2026-12-21",
        actual_minutes=75,
        quality="pass",
    )
    assert done["status"] == "completed" and done["completed_on"] == "2026-12-21"

    planned = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on=future)
    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        cleaning.record_visit_outcome(
            store, ACTOR, planned["id"], outcome="completed", actual_minutes=60
        )

    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        cleaning.report_issue(
            store,
            ACTOR,
            reported_by_staff_id=staff,
            detail="Missed area",
            reported_on=future,
            schedule_id=schedule["id"],
        )
    assert cleaning.list_issues(store) == []

    issue = cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        detail="Missed area",
        reported_on="2026-12-22",
        schedule_id=schedule["id"],
    )
    with pytest.raises(ValidationError, match="resolved_on cannot be in the future"):
        cleaning.resolve_issue(
            store,
            ACTOR,
            issue["id"],
            resolved_by_staff_id=staff,
            resolution="Cleaned again",
            resolved_on=future,
        )
    assert cleaning.list_issues(store)[0]["status"] == "open"

    resolved = cleaning.resolve_issue(
        store,
        ACTOR,
        issue["id"],
        resolved_by_staff_id=staff,
        resolution="Cleaned again",
        resolved_on="2026-12-23",
    )
    assert resolved["status"] == "resolved" and resolved["resolved_on"] == "2026-12-23"

    totals = cleaning.cleaning_report(store)["totals"]
    assert totals["completed"] == 1 and totals["average_actual_minutes"] == 75.0
    assert totals["open_issues"] == 0
