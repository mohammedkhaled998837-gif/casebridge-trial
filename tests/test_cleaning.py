"""Cleaning schedules, visits and issues."""

import pytest

from casebridge import cleaning
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR

# 2026-01-05 is a Monday (weekday 0).


def test_schedule_and_visit_lifecycle(clinic):
    store = clinic["store"]
    schedule = cleaning.add_schedule(
        store,
        ACTOR,
        code="cln-1",
        starts_on="2026-01-05",
        frequency="weekly",
        weekday=0,
        areas="secret areas",
        expected_minutes=90,
    )
    assert schedule["code"] == "CLN-1"
    with pytest.raises(RuleError):
        cleaning.add_schedule(store, ACTOR, code="CLN-1", starts_on="2026-01-05")
    with pytest.raises(ValidationError):
        cleaning.add_schedule(
            store, ACTOR, code="CLN-2", starts_on="2026-01-05", frequency="daily", weekday=0
        )
    with pytest.raises(ValidationError):  # Tuesday, not the Monday schedule
        cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-06")
    visit = cleaning.schedule_visit(
        store, ACTOR, schedule["id"], scheduled_on="2026-01-05", cleaner_name="Jo Cleaner"
    )
    with pytest.raises(RuleError):
        cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-05")
    with pytest.raises(ValidationError):
        cleaning.record_visit_outcome(store, ACTOR, visit["id"], outcome="completed")
    with pytest.raises(ValidationError):
        cleaning.record_visit_outcome(
            store, ACTOR, visit["id"], outcome="completed", actual_minutes=80, quality="fail"
        )
    done = cleaning.record_visit_outcome(
        store, ACTOR, visit["id"], outcome="completed", actual_minutes=80, quality="pass"
    )
    assert done["status"] == "completed" and done["completed_on"] == "2026-01-05"
    with pytest.raises(StateError):
        cleaning.record_visit_outcome(store, ACTOR, visit["id"], outcome="missed", issue_detail="x")
    missed_visit = cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-12")
    with pytest.raises(ValidationError):
        cleaning.record_visit_outcome(store, ACTOR, missed_visit["id"], outcome="missed")
    cleaning.record_visit_outcome(
        store, ACTOR, missed_visit["id"], outcome="missed", issue_detail="no access detail"
    )
    cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-19")
    report = cleaning.cleaning_report(store, as_of="2026-01-20")
    assert report["totals"]["completed"] == 1 and report["totals"]["missed"] == 1
    assert report["totals"]["completion_rate"] == 0.5
    assert report["totals"]["quality_pass_rate"] == 1.0
    assert report["totals"]["overdue_scheduled"] == 1
    assert "Jo Cleaner" not in str(report) and "secret areas" not in str(report)
    assert "no access" not in str(report)


def test_schedule_status_and_issues(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    schedule = cleaning.add_schedule(store, ACTOR, code="CLN-9", starts_on="2026-01-05")
    paused = cleaning.set_schedule_status(store, ACTOR, schedule["id"], status="paused")
    assert paused["status"] == "paused"
    with pytest.raises(StateError):
        cleaning.schedule_visit(store, ACTOR, schedule["id"], scheduled_on="2026-01-05")
    cleaning.set_schedule_status(store, ACTOR, schedule["id"], status="active")
    cleaning.set_schedule_status(store, ACTOR, schedule["id"], status="ended")
    with pytest.raises(StateError):
        cleaning.set_schedule_status(store, ACTOR, schedule["id"], status="active")
    with pytest.raises(ValidationError):
        cleaning.report_issue(store, ACTOR, reported_by_staff_id=staff, detail="dirty detail")
    issue = cleaning.report_issue(
        store,
        ACTOR,
        reported_by_staff_id=staff,
        schedule_id=schedule["id"],
        detail="dirty detail",
        severity="high",
        reported_on="2026-01-06",
    )
    report = cleaning.cleaning_report(store, as_of="2026-01-07")
    assert report["totals"]["open_high_issues"] == 1
    assert "dirty detail" not in str(report)
    resolved = cleaning.resolve_issue(
        store,
        ACTOR,
        issue["id"],
        resolved_by_staff_id=staff,
        resolution="recleaned detail",
        resolved_on="2026-01-07",
    )
    assert resolved["status"] == "resolved"
    with pytest.raises(StateError):
        cleaning.resolve_issue(
            store, ACTOR, issue["id"], resolved_by_staff_id=staff, resolution="again"
        )
    assert cleaning.list_issues(store, status="resolved")[0]["id"] == issue["id"]
    assert cleaning.list_schedules(store, status="ended")[0]["code"] == "CLN-9"
    assert cleaning.list_visits(store) == []
