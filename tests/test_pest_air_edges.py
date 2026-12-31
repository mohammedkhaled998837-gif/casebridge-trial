"""pest air edges: pest, gritting, air quality, continuity."""

import pytest

from casebridge import air_quality, continuity, gritting, pest_control
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_pest_treatment_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    c = pest_control.add_contract(store, ACTOR, code="pest-1", visit_interval_days=42)
    assert c["visit_overdue"] is True and c["next_visit_due_on"] is None
    with pytest.raises(ValidationError):
        pest_control.record_visit(
            store,
            ACTOR,
            c["id"],
            visited_by_staff_id=staff,
            activity_found="high",
            visited_on="2026-01-10",
        )
    c = pest_control.record_visit(
        store,
        ACTOR,
        c["id"],
        visited_by_staff_id=staff,
        activity_found="high",
        visited_on="2026-01-10",
        treatment_detail="bait stations",
    )
    assert c["status"] == "treatment" and c["next_visit_due_on"] == "2026-02-21"
    with pytest.raises(StateError):
        pest_control.end_contract(store, ACTOR, c["id"], note="done")
    c = pest_control.record_visit(
        store,
        ACTOR,
        c["id"],
        visited_by_staff_id=staff,
        activity_found="none",
        visited_on="2026-02-01",
    )
    assert c["status"] == "active"
    report = pest_control.pest_report(store, as_of="2026-04-01")
    assert len(report["visit_overdue"]) == 1
    with pytest.raises(RuleError):
        pest_control.add_contract(store, ACTOR, code="PEST-1")


def test_gritting_stock_never_negative(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    s = gritting.add_store(
        store, ACTOR, code="salt-1", capacity_kg=500, stock_kg=120, minimum_kg=100
    )
    assert s["below_minimum"] is False
    with pytest.raises(StateError):
        gritting.record_run(
            store,
            ACTOR,
            s["id"],
            run_by_staff_id=staff,
            salt_used_kg=200,
            gritting_threshold_c_x10=30,
        )
    run = gritting.record_run(
        store,
        ACTOR,
        s["id"],
        run_by_staff_id=staff,
        salt_used_kg=50,
        forecast_min_c_x10=-20,
        gritting_threshold_c_x10=30,
        run_on="2026-01-05",
    )
    assert run["stock_kg"] == 70 and run["below_minimum"] is True
    assert run["gritting_expected"] is True and run["forecast_min_c"] == -2.0
    with pytest.raises(ValidationError):
        gritting.restock(store, ACTOR, s["id"], kg=500)
    s = gritting.restock(store, ACTOR, s["id"], kg=430)
    assert s["stock_kg"] == 500 and s["headroom_kg"] == 0
    report = gritting.gritting_report(store)
    assert report["total_stock_kg"] == 500 and report["below_minimum"] == []


def test_air_bands_and_calibration(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    assert [air_quality.band_for(x) for x in (700, 900, 1200, 2000)] == [
        "good",
        "fair",
        "poor",
        "very_poor",
    ]
    m = air_quality.add_monitor(store, ACTOR, code="air-1", last_calibrated_on="2025-01-01")
    assert m["calibration_overdue"] is True
    with pytest.raises(ValidationError):
        air_quality.record_reading(
            store,
            ACTOR,
            m["id"],
            recorded_by_staff_id=staff,
            co2_ppm=1400,
            recorded_on="2026-01-10",
        )
    r = air_quality.record_reading(
        store,
        ACTOR,
        m["id"],
        recorded_by_staff_id=staff,
        co2_ppm=1400,
        recorded_on="2026-01-10",
        occupancy=12,
        ventilation_action="opened windows",
    )
    assert r["band"] == "poor" and r["latest_band"] == "poor"
    report = air_quality.air_report(store, as_of="2026-01-11")
    assert len(report["poor_air"]) == 1 and len(report["calibration_overdue"]) == 1
    m = air_quality.calibrate(store, ACTOR, m["id"], calibrated_on="2026-01-12")
    assert m["calibration_due_on"] == "2027-01-12"


def test_continuity_actions(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError):
        continuity.record_exercise(
            store,
            ACTOR,
            reference="bc-1",
            led_by_staff_id=staff,
            outcome="failed",
            exercised_on="2026-01-10",
        )
    e = continuity.record_exercise(
        store,
        ACTOR,
        reference="bc-1",
        led_by_staff_id=staff,
        scenario="power_loss",
        exercised_on="2026-01-10",
        participants=8,
        recovery_minutes=45,
        outcome="partial",
        findings_detail="generator slow",
    )
    a = continuity.add_action(
        store,
        ACTOR,
        e["id"],
        owner_staff_id=staff,
        action_detail="service generator",
        due_on="2026-02-01",
    )
    assert a["overdue"] is True  # due date in the past relative to today
    with pytest.raises(ValidationError):
        continuity.add_action(
            store, ACTOR, e["id"], owner_staff_id=staff, action_detail="x", due_on="2026-01-01"
        )
    report = continuity.continuity_report(store, as_of="2026-03-01")
    assert len(report["overdue_actions"]) == 1
    assert "fire" in report["never_exercised_scenarios"]
    done = continuity.complete_action(store, ACTOR, a["id"], completed_on="2026-03-02")
    assert done["status"] == "completed" and done["overdue"] is False
    with pytest.raises(StateError):
        continuity.complete_action(store, ACTOR, a["id"])
