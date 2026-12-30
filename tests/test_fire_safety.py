"""Fire safety equipment, checks and drills."""

import pytest

from casebridge import fire_safety
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_equipment_check_lifecycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = fire_safety.add_equipment(
        store,
        ACTOR,
        code="ext-1",
        location_detail="secret cupboard",
        installed_on="2026-01-01",
        service_due_on="2027-01-01",
        check_interval_days=30,
    )
    assert item["code"] == "EXT-1" and item["check_overdue"] is True and not item["ready"]
    with pytest.raises(RuleError):
        fire_safety.add_equipment(store, ACTOR, code="EXT-1")
    with pytest.raises(ValidationError):
        fire_safety.add_equipment(
            store, ACTOR, code="EXT-2", installed_on="2026-02-01", service_due_on="2026-01-01"
        )
    passed = fire_safety.record_check(
        store, ACTOR, item["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-01-10"
    )
    assert passed["ready"] and passed["next_check_due_on"] == "2026-02-09"
    with pytest.raises(ValidationError):
        fire_safety.record_check(
            store,
            ACTOR,
            item["id"],
            checked_by_staff_id=staff,
            outcome="fail",
            checked_on="2026-01-11",
        )
    with pytest.raises(ValidationError):
        fire_safety.record_check(
            store,
            ACTOR,
            item["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-09",
        )
    failed = fire_safety.record_check(
        store,
        ACTOR,
        item["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-01-20",
        fault_detail="pressure low",
    )
    assert failed["status"] == "out_of_service" and not failed["ready"]
    remedied = fire_safety.record_check(
        store,
        ACTOR,
        item["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-01-21",
        fault_detail="pressure low",
        remedied=True,
        service_due_on="2027-06-01",
    )
    assert remedied["status"] == "in_service" and remedied["service_due_on"] == "2027-06-01"
    assert [c["outcome"] for c in fire_safety.list_checks(store, equipment_id=item["id"])] == [
        "pass",
        "fail",
        "pass",
    ]
    retired = fire_safety.retire_equipment(store, ACTOR, item["id"], note="replaced")
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        fire_safety.retire_equipment(store, ACTOR, item["id"], note="again")
    with pytest.raises(StateError):
        fire_safety.record_check(
            store,
            ACTOR,
            item["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-02-01",
        )


def test_drills_and_report_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    fire_safety.add_equipment(
        store, ACTOR, code="EXT-9", location_detail="hidden place", service_due_on="2026-01-01"
    )
    good = fire_safety.record_drill(
        store,
        ACTOR,
        conducted_by_staff_id=staff,
        held_on="2026-01-05",
        evacuation_seconds=180,
        participants=12,
    )
    assert good["status"] == "closed" and good["closed_on"] == "2026-01-05"
    with pytest.raises(ValidationError):
        fire_safety.record_drill(
            store, ACTOR, conducted_by_staff_id=staff, outcome="issues_found", held_on="2026-01-06"
        )
    bad = fire_safety.record_drill(
        store,
        ACTOR,
        conducted_by_staff_id=staff,
        held_on="2026-01-06",
        evacuation_seconds=300,
        participants=10,
        outcome="issues_found",
        issues="blocked exit detail",
        follow_up_due_on="2026-01-10",
    )
    assert bad["status"] == "open"
    report = fire_safety.fire_report(store, as_of="2026-01-15")
    assert report["totals"]["drills"] == 2
    assert report["totals"]["average_evacuation_seconds"] == 240.0
    assert report["totals"]["service_overdue"] == 1
    assert len(report["drill_follow_up_overdue"]) == 1
    assert "hidden place" not in str(report) and "blocked exit" not in str(report)
    closed = fire_safety.close_drill(
        store,
        ACTOR,
        bad["id"],
        closed_by_staff_id=staff,
        closed_on="2026-01-16",
        note="exit cleared",
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        fire_safety.close_drill(store, ACTOR, bad["id"], closed_by_staff_id=staff, note="x")
    assert len(fire_safety.list_drills(store, status="closed")) == 2
    assert fire_safety.list_equipment(store, kind="extinguisher")[0]["code"] == "EXT-9"
