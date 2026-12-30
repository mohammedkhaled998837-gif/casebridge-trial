"""generators cctv edges: generators, EV chargers, CCTV cameras, solar arrays."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    cctv_cameras,
    csv_exports,
    ev_chargers,
    generators,
    observability,
    solar_arrays,
)
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_generator_readiness_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    gen = generators.add_generator(store, ACTOR, code="gen-1", test_interval_days=30)
    assert gen["test_overdue"] is True and gen["next_test_due_on"] is None
    with pytest.raises(ValidationError):
        generators.record_test(
            store,
            ACTOR,
            gen["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        generators.record_test(
            store,
            ACTOR,
            gen["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            started_ok=False,
        )
    with pytest.raises(ValidationError):
        generators.record_test(
            store,
            ACTOR,
            gen["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            fuel_pct=10,
        )
    gen = generators.record_test(
        store,
        ACTOR,
        gen["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-10",
        started_ok=False,
        defects_detail="starter motor",
    )
    assert gen["status"] == "not_ready" and gen["next_test_due_on"] == "2026-02-09"
    gen = generators.record_test(
        store,
        ACTOR,
        gen["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-20",
        fuel_pct=60,
        defects_detail="coolant weep",
    )
    assert gen["status"] == "ready" and gen["latest_outcome"] == "advisory"
    gen = generators.record_test(
        store,
        ACTOR,
        gen["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-01",
        fuel_pct=20,
    )
    assert gen["status"] == "not_ready" and gen["fuel_low"] is True
    report = generators.generator_report(store, as_of="2026-03-15")
    assert len(report["not_ready"]) == 1 and len(report["fuel_low"]) == 1
    assert len(report["test_overdue"]) == 1
    with pytest.raises(RuleError):
        generators.add_generator(store, ACTOR, code="GEN-1")
    generators.decommission_generator(store, ACTOR, gen["id"], note="replaced")
    with pytest.raises(StateError):
        generators.record_test(store, ACTOR, gen["id"], tested_by_staff_id=staff, outcome="pass")


def test_ev_charger_availability_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    charger = ev_chargers.add_charger(store, ACTOR, code="ev-1", connector="ccs", power_kw_x10=500)
    assert charger["power_kw"] == 50.0 and charger["inspection_overdue"] is True
    with pytest.raises(ValidationError):
        ev_chargers.record_inspection(
            store,
            ACTOR,
            charger["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-10",
            cable_ok=False,
        )
    with pytest.raises(ValidationError):
        ev_chargers.record_inspection(
            store,
            ACTOR,
            charger["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-10",
            earth_tested=False,
        )
    charger = ev_chargers.record_inspection(
        store,
        ACTOR,
        charger["id"],
        inspected_by_staff_id=staff,
        outcome="fail",
        inspected_on="2026-01-10",
        cable_ok=False,
        defects_detail="split cable sheath",
    )
    assert charger["status"] == "out_of_service"
    charger = ev_chargers.record_inspection(
        store,
        ACTOR,
        charger["id"],
        inspected_by_staff_id=staff,
        outcome="advisory",
        inspected_on="2026-01-15",
        defects_detail="worn holster",
    )
    assert charger["status"] == "in_use" and charger["latest_outcome"] == "advisory"
    report = ev_chargers.charger_report(store, as_of="2026-08-01")
    assert report["available_kw"] == 50.0 and len(report["advisory"]) == 1
    assert len(report["inspection_overdue"]) == 1
    with pytest.raises(ValidationError):
        ev_chargers.add_charger(store, ACTOR, code="EV-2", connector="usb")
    ev_chargers.decommission_charger(store, ACTOR, charger["id"], note="removed")
    with pytest.raises(StateError):
        ev_chargers.record_inspection(
            store, ACTOR, charger["id"], inspected_by_staff_id=staff, outcome="pass"
        )


def test_cctv_retention_and_fault_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    camera = cctv_cameras.add_camera(
        store, ACTOR, code="cam-1", retention_target_days=31, check_interval_days=30
    )
    assert camera["check_overdue"] is True and camera["latest_verdict"] is None
    with pytest.raises(ValidationError):
        cctv_cameras.record_check(
            store,
            ACTOR,
            camera["id"],
            checked_by_staff_id=staff,
            checked_on="2026-01-10",
            recording_ok=False,
        )
    camera = cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=staff,
        checked_on="2026-01-10",
        retention_days_observed=20,
    )
    assert camera["status"] == "in_use" and camera["latest_verdict"] == "short_retention"
    assert camera["retention_short"] is True
    camera = cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=staff,
        checked_on="2026-01-20",
        recording_ok=False,
        retention_days_observed=0,
        findings_detail="recorder offline",
    )
    assert camera["status"] == "fault" and camera["latest_verdict"] == "fault"
    camera = cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=staff,
        checked_on="2026-01-25",
        retention_days_observed=35,
    )
    assert camera["status"] == "in_use" and camera["latest_verdict"] == "ok"
    assert camera["next_check_due_on"] == "2026-02-24"
    report = cctv_cameras.camera_report(store, as_of="2026-03-01")
    assert len(report["check_overdue"]) == 1 and report["fault"] == []
    checks = cctv_cameras.list_checks(store, camera_id=camera["id"])
    assert [c["verdict"] for c in checks] == ["short_retention", "fault", "ok"]
    cctv_cameras.retire_camera(store, ACTOR, camera["id"], note="replaced")
    with pytest.raises(StateError):
        cctv_cameras.record_check(store, ACTOR, camera["id"], checked_by_staff_id=staff)


def test_solar_generation_verdicts(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    array = solar_arrays.add_array(
        store,
        ACTOR,
        code="pv-1",
        capacity_kwp_x10=250,
        panels=60,
        fault_ratio_pct=50,
        underperforming_ratio_pct=80,
    )
    assert array["capacity_kwp"] == 25.0 and array["reading_stale"] is True
    with pytest.raises(ValidationError):
        solar_arrays.record_reading(
            store,
            ACTOR,
            array["id"],
            recorded_by_staff_id=staff,
            generation_kwh_x10=100,
            expected_kwh_x10=1000,
            recorded_on="2026-01-10",
        )
    array = solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=staff,
        generation_kwh_x10=100,
        expected_kwh_x10=1000,
        recorded_on="2026-01-10",
        findings_detail="string fuse blown",
    )
    assert array["status"] == "fault" and array["latest_ratio_pct"] == 10
    array = solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=staff,
        generation_kwh_x10=700,
        expected_kwh_x10=1000,
        recorded_on="2026-01-20",
    )
    assert array["status"] == "in_use" and array["latest_verdict"] == "underperforming"
    array = solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=staff,
        generation_kwh_x10=950,
        expected_kwh_x10=1000,
        recorded_on="2026-02-01",
    )
    assert array["latest_verdict"] == "ok" and array["total_generation_kwh"] == 175.0
    report = solar_arrays.array_report(store, as_of="2026-03-15")
    assert report["installed_kwp"] == 25.0 and len(report["reading_stale"]) == 1
    with pytest.raises(ValidationError):
        solar_arrays.record_reading(
            store,
            ACTOR,
            array["id"],
            recorded_by_staff_id=staff,
            generation_kwh_x10=0,
            expected_kwh_x10=0,
        )
    solar_arrays.decommission_array(store, ACTOR, array["id"], note="roof works")
    with pytest.raises(StateError):
        solar_arrays.record_reading(
            store,
            ACTOR,
            array["id"],
            recorded_by_staff_id=staff,
            generation_kwh_x10=10,
            expected_kwh_x10=10,
        )


def test_generators_cctv_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    gen = generators.add_generator(store, ACTOR, code="GEN-9", location_detail="yard shed")
    generators.record_test(
        store,
        ACTOR,
        gen["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-10",
        started_ok=False,
        defects_detail="flat battery",
    )
    camera = cctv_cameras.add_camera(store, ACTOR, code="CAM-9")
    cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=staff,
        checked_on="2026-01-10",
        retention_days_observed=10,
    )
    items = attention.attention_report(store, as_of="2026-01-11", choices=CHOICES)["items"]
    areas = {(i["severity"], i["area"]) for i in items}
    assert ("high", "generators") in areas
    assert ("medium", "cctv_cameras") in areas
    health = observability.health(store)
    assert health["generators_not_ready"] == 1
    assert health["cctv_retention_short"] == 1
    assert health["generator_tests"] == 1
    assert health["schema_version"] == 46
    metrics = observability.metrics_text(store)
    assert "casebridge_generators_not_ready 1" in metrics
    assert "casebridge_cctv_retention_short 1" in metrics
    for table in ("generators", "generator_tests", "cctv_cameras", "solar_readings"):
        columns, query = csv_exports.EXPORT_QUERIES[table]
        assert "location_detail" not in columns and "location_detail" not in query
        assert "defects_detail" not in columns and "findings_detail" not in columns
