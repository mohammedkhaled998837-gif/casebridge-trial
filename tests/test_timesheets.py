"""Timesheets: week discipline, caps, approval segregation, locking."""

import pytest

from casebridge import timesheets
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter

WEEK = "2026-01-05"  # a Monday


def _sheet(clinic, **kw):
    kw.setdefault("staff_id", clinic["attorney"]["id"])
    kw.setdefault("week_start_on", WEEK)
    kw.setdefault("contracted_minutes", 2_250)
    return timesheets.create_timesheet(clinic["store"], ACTOR, max_week_minutes=4800, **kw)


def test_week_must_start_monday_and_be_unique(clinic):
    with pytest.raises(ValidationError):
        _sheet(clinic, week_start_on="2026-01-06")
    sheet = _sheet(clinic)
    assert sheet["week_end_on"] == "2026-01-11"
    with pytest.raises(RuleError):
        _sheet(clinic)
    other = _sheet(clinic, staff_id=clinic["supervisor"]["id"], contracted_minutes=0)
    assert other["staff_name"] == "Sue Park"


def test_entries_within_week_and_caps(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    sheet = _sheet(clinic)
    with pytest.raises(ValidationError):
        timesheets.add_entry(
            store,
            ACTOR,
            max_day_minutes=960,
            max_week_minutes=4800,
            timesheet_id=sheet["id"],
            work_date="2026-01-12",
            minutes=60,
        )
    updated = timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=480,
        category="casework",
        matter_id=matter["id"],
    )
    assert updated["total_minutes"] == 480
    assert updated["minutes_by_category"] == {"casework": 480}
    with pytest.raises(RuleError):
        timesheets.add_entry(
            store,
            ACTOR,
            max_day_minutes=960,
            max_week_minutes=4800,
            timesheet_id=sheet["id"],
            work_date="2026-01-05",
            minutes=600,
        )
    entry_id = updated["entries"][0]["id"]
    cleared = timesheets.remove_entry(store, ACTOR, entry_id)
    assert cleared["total_minutes"] == 0
    with pytest.raises(ValidationError):
        timesheets.add_entry(
            store,
            ACTOR,
            max_day_minutes=960,
            max_week_minutes=4800,
            timesheet_id=sheet["id"],
            work_date="2026-01-05",
            minutes=0,
        )
    with pytest.raises(ValidationError):
        timesheets.add_entry(
            store,
            ACTOR,
            max_day_minutes=960,
            max_week_minutes=4800,
            timesheet_id=sheet["id"],
            work_date="2026-01-05",
            minutes=60,
            category="napping",
        )


def test_submit_approve_lock_flow(clinic):
    store = clinic["store"]
    sheet = _sheet(clinic, contracted_minutes=480)
    with pytest.raises(RuleError):
        timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-12")
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=540,
    )
    submitted = timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-12")
    assert submitted["status"] == "submitted"
    assert submitted["overtime_minutes"] == 60
    with pytest.raises(StateError):
        timesheets.add_entry(
            store,
            ACTOR,
            max_day_minutes=960,
            max_week_minutes=4800,
            timesheet_id=sheet["id"],
            work_date="2026-01-06",
            minutes=60,
        )
    with pytest.raises(RuleError):
        timesheets.decide_timesheet(
            store,
            ACTOR,
            sheet["id"],
            decision="approved",
            decided_by_staff_id=clinic["attorney"]["id"],
            on="2026-01-13",
        )
    approved = timesheets.decide_timesheet(
        store,
        ACTOR,
        sheet["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-13",
    )
    assert approved["status"] == "approved"
    locked = timesheets.lock_timesheet(store, ACTOR, sheet["id"], on="2026-01-31")
    assert locked["status"] == "locked" and locked["locked_on"] == "2026-01-31"
    with pytest.raises(StateError):
        timesheets.lock_timesheet(store, ACTOR, sheet["id"], on="2026-02-01")


def test_rejection_reopens_for_correction(clinic):
    store = clinic["store"]
    sheet = _sheet(clinic)
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=300,
    )
    timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-12")
    with pytest.raises(ValidationError):
        timesheets.decide_timesheet(
            store,
            ACTOR,
            sheet["id"],
            decision="rejected",
            decided_by_staff_id=clinic["supervisor"]["id"],
            on="2026-01-13",
        )
    rejected = timesheets.decide_timesheet(
        store,
        ACTOR,
        sheet["id"],
        decision="rejected",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-13",
        note="Tuesday is missing",
    )
    assert rejected["status"] == "rejected"
    fixed = timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-06",
        minutes=300,
        category="administration",
    )
    assert fixed["total_minutes"] == 600
    resubmitted = timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-14")
    assert resubmitted["decision_note"] == "" and resubmitted["decided_by_staff_id"] is None


def test_decider_must_be_supervisor_or_coordinator(clinic):
    from casebridge import intakes

    store = clinic["store"]
    paralegal = intakes.add_staff(
        store, ACTOR, name="Jo Fox", role="paralegal", languages="en", capacity=20
    )
    sheet = _sheet(clinic)
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=60,
    )
    timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-12")
    with pytest.raises(RuleError):
        timesheets.decide_timesheet(
            store,
            ACTOR,
            sheet["id"],
            decision="approved",
            decided_by_staff_id=paralegal["id"],
            on="2026-01-13",
        )
    with pytest.raises(ValidationError):
        timesheets.decide_timesheet(
            store,
            ACTOR,
            sheet["id"],
            decision="approved",
            decided_by_staff_id=clinic["supervisor"]["id"],
            on="2026-01-01",
        )


def test_report_missing_awaiting_and_matter_minutes(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    sheet = _sheet(clinic, contracted_minutes=480)
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=sheet["id"],
        work_date="2026-01-05",
        minutes=540,
        matter_id=matter["id"],
    )
    report = timesheets.timesheets_report(store, week_start_on=WEEK, as_of="2026-01-12")
    assert report["totals"]["missing_timesheets"] == 1  # supervisor has none
    assert report["missing_staff"][0]["name"] == "Sue Park"
    assert report["totals"]["approved_minutes"] == 0
    timesheets.submit_timesheet(store, ACTOR, sheet["id"], on="2026-01-12")
    report = timesheets.timesheets_report(store, week_start_on=WEEK, as_of="2026-01-12")
    assert report["totals"]["awaiting_decision"] == 1
    timesheets.decide_timesheet(
        store,
        ACTOR,
        sheet["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-13",
    )
    report = timesheets.timesheets_report(store, as_of="2026-01-08")
    assert report["week_start_on"] == WEEK
    assert report["totals"]["approved_minutes"] == 0
    assert report["totals"]["draft_minutes"] == 540
    assert report["matter_minutes"] == []
    report = timesheets.timesheets_report(store, week_start_on=WEEK, as_of="2026-01-13")
    assert report["totals"]["approved_minutes"] == 540
    assert report["totals"]["approved_overtime_minutes"] == 60
    assert report["matter_minutes"] == [{"matter_id": matter["id"], "minutes": 540}]
    assert report["approved_minutes_by_category"] == {"casework": 540}
    listed = timesheets.list_timesheets(store, status="approved", week_start_on=WEEK)
    assert [s["id"] for s in listed] == [sheet["id"]]


def test_copy_week_day_shifts_entries(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    first = _sheet(clinic)
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=first["id"],
        work_date="2026-01-05",
        minutes=480,
        matter_id=matter["id"],
    )
    timesheets.add_entry(
        store,
        ACTOR,
        max_day_minutes=960,
        max_week_minutes=4800,
        timesheet_id=first["id"],
        work_date="2026-01-07",
        minutes=240,
        category="administration",
    )
    second = _sheet(clinic, week_start_on="2026-01-12")
    copied = timesheets.copy_week(
        store,
        ACTOR,
        timesheet_id=second["id"],
        source_timesheet_id=first["id"],
        max_day_minutes=960,
        max_week_minutes=4800,
    )
    assert copied["total_minutes"] == 720
    assert [e["work_date"] for e in copied["entries"]] == ["2026-01-12", "2026-01-14"]
    assert copied["entries"][0]["matter_id"] == matter["id"]
    with pytest.raises(RuleError):
        timesheets.copy_week(
            store,
            ACTOR,
            timesheet_id=second["id"],
            source_timesheet_id=first["id"],
            max_day_minutes=960,
            max_week_minutes=4800,
        )
    other = _sheet(clinic, staff_id=clinic["supervisor"]["id"], week_start_on="2026-01-12")
    with pytest.raises(RuleError):
        timesheets.copy_week(
            store,
            ACTOR,
            timesheet_id=other["id"],
            source_timesheet_id=first["id"],
            max_day_minutes=960,
            max_week_minutes=4800,
        )
    with pytest.raises(ValidationError):
        timesheets.copy_week(
            store,
            ACTOR,
            timesheet_id=first["id"],
            source_timesheet_id=first["id"],
            max_day_minutes=960,
            max_week_minutes=4800,
        )
