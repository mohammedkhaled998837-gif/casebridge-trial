"""A past-day cleaning report stands on that day.

Hand calculation: schedule CLN-1 starts Monday 2026-03-02. Its
2 March visit completes that day in 80 minutes, quality pass; its
30 March visit is still only scheduled on 31 March. A high issue
is reported 3 March and still open on 31 March. So the 31 March
report is 1 schedule, 2 visits, 1 completed, 1 overdue scheduled,
completion rate 1.0 (the one decided visit completed), average
80.0 minutes, 1 open issue and 1 open high issue.

April then completes the 30 March visit on 2 April in 40 minutes,
starts schedule CLN-2 on 6 April with a visit completed that day
in 60 minutes, resolves the March issue on 10 April and reports
a new high issue on 12 April. None of that may move 31 March.
The 30 April report is 2 schedules, 3 visits, 3 completed,
average (80 + 40 + 60) / 3 = 60.0 minutes, 1 open high issue.
"""

from casebridge import cleaning
from tests.conftest import ACTOR


def test_past_day_cleaning_report_keeps_that_day(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    schedule = cleaning.add_schedule(
        store,
        ACTOR,
        code="CLN-1",
        starts_on="2026-03-02",
        frequency="weekly",
        weekday=0,
        expected_minutes=90,
    )
    first = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-03-02")
    cleaning.record_visit_outcome(
        store,
        ACTOR,
        first["id"],
        outcome="completed",
        completed_on="2026-03-02",
        actual_minutes=80,
        quality="pass",
    )
    second = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-03-30")
    issue = cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        schedule_id=schedule["id"],
        detail="dirty detail",
        severity="high",
        reported_on="2026-03-03",
    )
    march = cleaning.cleaning_report(store, as_of="2026-03-31")
    assert march["totals"] == {
        "schedules": 1,
        "active_schedules": 1,
        "visits": 2,
        "completed": 1,
        "missed": 0,
        "cancelled": 0,
        "overdue_scheduled": 1,
        "completion_rate": 1.0,
        "quality_pass_rate": 1.0,
        "average_actual_minutes": 80.0,
        "open_issues": 1,
        "open_high_issues": 1,
    }
    assert [row["code"] for row in march["schedules"]] == ["CLN-1"]
    assert march["schedules"][0]["visits"] == 2
    assert march["schedules"][0]["completed_visits"] == 1

    cleaning.record_visit_outcome(
        store,
        ACTOR,
        second["id"],
        outcome="completed",
        completed_on="2026-04-02",
        actual_minutes=40,
        quality="pass",
    )
    later = cleaning.add_schedule(
        store,
        ACTOR,
        code="CLN-2",
        starts_on="2026-04-06",
        frequency="weekly",
        weekday=0,
        expected_minutes=60,
    )
    third = cleaning.schedule_visit(store, ACTOR, later["id"], scheduled_on="2026-04-06")
    cleaning.record_visit_outcome(
        store,
        ACTOR,
        third["id"],
        outcome="completed",
        completed_on="2026-04-06",
        actual_minutes=60,
        quality="pass",
    )
    cleaning.resolve_issue(
        store,
        ACTOR,
        issue["id"],
        resolved_by_staff_id=staff,
        resolution="recleaned detail",
        resolved_on="2026-04-10",
    )
    cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        schedule_id=later["id"],
        detail="new dirty detail",
        severity="high",
        reported_on="2026-04-12",
    )

    assert cleaning.cleaning_report(store, as_of="2026-03-31") == march
    april = cleaning.cleaning_report(store, as_of="2026-04-30")
    assert april["totals"]["schedules"] == 2
    assert april["totals"]["visits"] == 3
    assert april["totals"]["completed"] == 3
    assert april["totals"]["average_actual_minutes"] == 60.0
    assert april["totals"]["open_high_issues"] == 1
    assert [row["code"] for row in april["schedules"]] == ["CLN-1", "CLN-2"]
