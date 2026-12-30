"""gas vents edges: gas detectors, dampers, vents, sewage pumps."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    csv_exports,
    fire_dampers,
    gas_detectors,
    observability,
    sewage_pumps,
    smoke_vents,
)
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_gas_detector_calibration_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    detector = gas_detectors.add_detector(store, ACTOR, code="gas-1", sensor_count=4)
    assert detector["calibration_overdue"] is True
    assert detector["next_calibration_due_on"] is None
    with pytest.raises(RuleError):
        gas_detectors.add_detector(store, ACTOR, code="GAS-1")
    with pytest.raises(ValidationError):
        gas_detectors.add_detector(store, ACTOR, code="GAS-2", gas_type="radon")
    with pytest.raises(ValidationError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="fail",
            calibrated_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="pass",
            calibrated_on="2026-01-10",
            sensors_tested=3,
        )
    with pytest.raises(ValidationError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="pass",
            calibrated_on="2026-01-10",
            zero_drift_pct=-8,
        )
    with pytest.raises(ValidationError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="advisory",
            calibrated_on="2026-01-10",
            sensors_tested=2,
            sensors_failed=3,
        )
    detector = gas_detectors.record_calibration(
        store,
        ACTOR,
        detector["id"],
        calibrated_by_staff_id=staff,
        outcome="advisory",
        calibrated_on="2026-01-10",
        zero_drift_pct=9,
        span_error_pct=4,
        defects_detail="zero drifting up",
    )
    assert detector["status"] == "in_use" and detector["drift_high"] is True
    assert detector["span_high"] is False
    detector = gas_detectors.record_calibration(
        store,
        ACTOR,
        detector["id"],
        calibrated_by_staff_id=staff,
        outcome="advisory",
        calibrated_on="2026-02-10",
        sensors_failed=1,
        span_error_pct=15,
        alarm_ok=False,
        defects_detail="sensor dead, span out, alarm silent",
    )
    assert detector["status"] == "out_of_service" and detector["span_high"] is True
    assert detector["alarm_faulty"] is True
    detector = gas_detectors.record_calibration(
        store,
        ACTOR,
        detector["id"],
        calibrated_by_staff_id=staff,
        outcome="pass",
        calibrated_on="2026-03-10",
        zero_drift_pct=2,
        span_error_pct=3,
    )
    assert detector["status"] == "in_use"
    assert detector["next_calibration_due_on"] == "2026-09-08"
    with pytest.raises(ValidationError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="pass",
            calibrated_on="2026-03-01",
        )
    report = gas_detectors.gas_detector_report(store, as_of="2026-03-11")
    assert report["out_of_service"] == [] and report["drift_high"] == []
    assert len(gas_detectors.list_calibrations(store, detector_id=detector["id"])) == 3
    assert gas_detectors.list_detectors(store, gas_type="methane")[0]["code"] == "GAS-1"
    detector = gas_detectors.decommission_detector(
        store, ACTOR, detector["id"], note="plant room refitted"
    )
    assert detector["status"] == "decommissioned"
    assert detector["calibration_overdue"] is False
    with pytest.raises(StateError):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            outcome="pass",
            calibrated_on="2026-04-01",
        )


def test_fire_damper_drop_test_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    damper = fire_dampers.add_damper(
        store, ACTOR, code="fd-1", duct_width_mm=600, duct_height_mm=400
    )
    assert damper["duct_area_m2_x100"] == 24 and damper["test_overdue"] is True
    with pytest.raises(ValidationError):
        fire_dampers.record_test(
            store,
            ACTOR,
            damper["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            blades_closed_pct=80,
        )
    with pytest.raises(ValidationError):
        fire_dampers.record_test(
            store,
            ACTOR,
            damper["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            reset_ok=False,
        )
    damper = fire_dampers.record_test(
        store,
        ACTOR,
        damper["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        blades_closed_pct=97,
        reset_ok=False,
        defects_detail="blades stiff, left shut",
    )
    assert damper["status"] == "in_use" and damper["blades_incomplete"] is True
    assert damper["reset_pending"] is True
    damper = fire_dampers.record_test(
        store,
        ACTOR,
        damper["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-10",
        blades_closed_pct=60,
        obstruction_found=True,
        defects_detail="cable tray through duct",
    )
    assert damper["status"] == "out_of_service" and damper["obstructed"] is True
    damper = fire_dampers.record_test(
        store, ACTOR, damper["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-03-10"
    )
    assert damper["status"] == "in_use" and damper["next_test_due_on"] == "2027-03-10"
    report = fire_dampers.damper_report(store, as_of="2026-03-11")
    assert report["out_of_service"] == [] and report["reset_pending"] == []
    assert len(fire_dampers.list_tests(store, damper_id=damper["id"])) == 3
    damper = fire_dampers.decommission_damper(store, ACTOR, damper["id"], note="duct removed")
    assert damper["status"] == "decommissioned" and damper["test_overdue"] is False
    with pytest.raises(StateError):
        fire_dampers.decommission_damper(store, ACTOR, damper["id"], note="again")


def test_smoke_vent_opening_test_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    vent = smoke_vents.add_vent(
        store, ACTOR, code="aov-1", vent_area_m2_x100=150, min_opening_angle_deg=60
    )
    assert vent["test_overdue"] is True
    with pytest.raises(ValidationError):
        smoke_vents.record_test(
            store,
            ACTOR,
            vent["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            opening_angle_deg=45,
        )
    with pytest.raises(ValidationError):
        smoke_vents.record_test(
            store,
            ACTOR,
            vent["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            battery_ok=False,
        )
    vent = smoke_vents.record_test(
        store,
        ACTOR,
        vent["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        opening_angle_deg=75,
        battery_ok=False,
        defects_detail="battery flat",
    )
    assert vent["status"] == "in_use" and vent["battery_faulty"] is True
    assert vent["angle_short"] is False
    vent = smoke_vents.record_test(
        store,
        ACTOR,
        vent["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-10",
        opening_angle_deg=30,
        manual_override_ok=False,
        defects_detail="actuator seized",
    )
    assert vent["status"] == "out_of_service" and vent["angle_short"] is True
    assert vent["override_failed"] is True
    report = smoke_vents.vent_report(store, as_of="2026-02-11")
    assert len(report["out_of_service"]) == 1
    assert report["available_area_m2_x100"] == 0
    vent = smoke_vents.record_test(
        store,
        ACTOR,
        vent["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-03-10",
        opening_angle_deg=90,
    )
    assert vent["status"] == "in_use" and vent["next_test_due_on"] == "2026-04-09"
    report = smoke_vents.vent_report(store, as_of="2026-03-11")
    assert report["available_area_m2_x100"] == 150
    assert len(smoke_vents.list_tests(store, vent_id=vent["id"])) == 3
    vent = smoke_vents.decommission_vent(store, ACTOR, vent["id"], note="roof replaced")
    assert vent["status"] == "decommissioned" and vent["test_overdue"] is False


def test_sewage_pump_check_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    station = sewage_pumps.add_station(
        store, ACTOR, code="sp-1", pump_count=2, chamber_capacity_litres=2000
    )
    assert station["check_overdue"] is True and station["stored_litres"] is None
    with pytest.raises(ValidationError):
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            pumps_running=1,
            pumps_failed=1,
        )
    with pytest.raises(ValidationError):
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            outcome="advisory",
            checked_on="2026-01-10",
            pumps_running=2,
            pumps_failed=1,
        )
    with pytest.raises(ValidationError):
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            level_pct=85,
        )
    station = sewage_pumps.record_check(
        store,
        ACTOR,
        station["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-10",
        pumps_running=1,
        pumps_failed=1,
        level_pct=85,
        high_level_alarm_ok=False,
        defects_detail="duty pump tripped, alarm silent",
    )
    assert station["status"] == "in_use" and station["degraded"] is True
    assert station["high_level"] is True and station["stored_litres"] == 1700
    assert station["alarm_faulty"] is True
    station = sewage_pumps.record_check(
        store,
        ACTOR,
        station["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-02-10",
        pumps_running=0,
        pumps_failed=2,
        level_pct=95,
        defects_detail="both pumps tripped",
    )
    assert station["status"] == "out_of_service" and station["degraded"] is False
    station = sewage_pumps.record_check(
        store,
        ACTOR,
        station["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-03-10",
        level_pct=30,
    )
    assert station["status"] == "in_use" and station["next_check_due_on"] == "2026-04-09"
    assert station["stored_litres"] == 600
    report = sewage_pumps.station_report(store, as_of="2026-03-11")
    assert report["out_of_service"] == [] and report["high_level"] == []
    assert len(sewage_pumps.list_checks(store, station_id=station["id"])) == 3
    station = sewage_pumps.decommission_station(
        store, ACTOR, station["id"], note="mains drainage connected"
    )
    assert station["status"] == "decommissioned" and station["check_overdue"] is False
    with pytest.raises(StateError):
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-04-01",
        )


def test_gas_vents_attention_csv_and_health(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    detector = gas_detectors.add_detector(store, ACTOR, code="GAS-9")
    gas_detectors.record_calibration(
        store,
        ACTOR,
        detector["id"],
        calibrated_by_staff_id=staff,
        outcome="fail",
        calibrated_on="2026-01-10",
        sensors_failed=1,
        defects_detail="sensor dead",
    )
    station = sewage_pumps.add_station(store, ACTOR, code="SP-9")
    sewage_pumps.record_check(
        store,
        ACTOR,
        station["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-10",
        pumps_running=1,
        pumps_failed=1,
        level_pct=90,
        defects_detail="duty pump tripped",
    )
    vent = smoke_vents.add_vent(store, ACTOR, code="AOV-9")
    smoke_vents.record_test(
        store, ACTOR, vent["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-01-05"
    )
    items = attention.attention_report(store, as_of="2026-02-10", choices=CHOICES)["items"]
    areas = {(i["severity"], i["area"]) for i in items}
    assert ("high", "gas_detectors") in areas
    assert ("medium", "sewage_pumps") in areas
    assert ("medium", "smoke_vents") in areas
    for table in (
        "gas_detectors",
        "gas_detector_calibrations",
        "fire_dampers",
        "fire_damper_tests",
        "smoke_vents",
        "smoke_vent_tests",
        "sewage_pumps",
        "sewage_pump_checks",
    ):
        columns, _query = csv_exports.EXPORT_QUERIES[table]
        assert "location_detail" not in columns and "defects_detail" not in columns
        assert "note" not in columns
    health = observability.health(store)
    assert health["gas_detectors_out_of_service"] == 1
    assert health["sewage_pumps_out_of_service"] == 0
    assert health["smoke_vent_test_overdue"] >= 1
    assert health["schema_version"] == 50
    metrics = observability.metrics_text(store)
    assert "casebridge_gas_detectors_out_of_service 1" in metrics
    assert "casebridge_sewage_pump_check_overdue" in metrics
