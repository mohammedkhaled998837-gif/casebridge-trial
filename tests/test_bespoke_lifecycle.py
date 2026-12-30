"""Rounds 29-32 lifecycle bodies derive from spec plus domain hooks."""

from __future__ import annotations

import pytest

from casebridge import (
    equipment_specs_forklifts_racking,
    equipment_specs_fume_cupboards_autoclaves,
    equipment_specs_gas_detectors_fire_dampers,
    equipment_specs_lightning_compressors,
    forklifts,
    fuel_tanks,
    gas_detectors,
    hoists,
    pallet_racking,
    sewage_pumps,
)
from casebridge.errors import StateError, ValidationError

ACTOR = "coordinator"
REGISTRIES = (
    equipment_specs_lightning_compressors.SPECS,
    equipment_specs_gas_detectors_fire_dampers.SPECS,
    equipment_specs_fume_cupboards_autoclaves.SPECS,
    equipment_specs_forklifts_racking.SPECS,
)


def test_bespoke_registries_declare_lifecycle_facts() -> None:
    for specs in REGISTRIES:
        assert len(specs) == 4
        for spec in specs:
            assert len(spec.field_ranges) == len(spec.fields)
            assert len(spec.metric_ranges) == len(spec.metrics)
            assert spec.interval_range[0] <= spec.interval <= spec.interval_range[1]
            for name, choices in spec.text_choices:
                assert name in dict(spec.text_fields)
                assert choices


def test_forklifts_extractors_plain_specs_declare_judgements() -> None:
    for spec in equipment_specs_forklifts_racking.SPECS:
        assert len(spec.judgements) == len(spec.metrics)
        assert spec.available_key
        assert spec.sound_parts
        assert len(spec.flag_keys) == len(spec.flag_columns)


def test_keyword_item_id_records(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    tank = fuel_tanks.add_tank(store, ACTOR, code="FT-1")
    done = fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank_id=tank["id"],
        inspected_by_staff_id=staff,
        inspected_on="2026-02-01",
        outcome="pass",
    )
    assert done["status"] == "in_use"
    detector = gas_detectors.add_detector(store, ACTOR, code="GD-1")
    done = gas_detectors.record_calibration(
        store,
        ACTOR,
        detector_id=detector["id"],
        calibrated_by_staff_id=staff,
        calibrated_on="2026-02-01",
        outcome="pass",
    )
    assert done["status"] == "in_use"
    hoist = hoists.add_hoist(store, ACTOR, code="HO-1")
    done = hoists.record_test(
        store,
        ACTOR,
        hoist_id=hoist["id"],
        tested_by_staff_id=staff,
        tested_on="2026-02-01",
        outcome="pass",
    )
    assert done["status"] == "in_use"
    forklift = forklifts.add_forklift(store, ACTOR, code="FK-1")
    done = forklifts.record_test(
        store,
        ACTOR,
        forklift_id=forklift["id"],
        tested_by_staff_id=staff,
        tested_on="2026-02-01",
        outcome="pass",
    )
    assert done["status"] == "in_use"
    assert done["beacon_faulty"] is False


def test_fuel_pass_requires_no_leak_before_record(clinic) -> None:
    store = clinic["store"]
    tank = fuel_tanks.add_tank(store, ACTOR, code="FT-2")
    with pytest.raises(ValidationError, match="no leak"):
        fuel_tanks.record_inspection(
            store,
            ACTOR,
            tank["id"],
            inspected_by_staff_id=clinic["attorney"]["id"],
            inspected_on="2026-02-01",
            outcome="pass",
            leak_detected=True,
        )
    assert fuel_tanks.list_tanks(store)[0]["inspections"] == 0


def test_sewage_cross_check_and_decommissioned_message(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    station = sewage_pumps.add_station(store, ACTOR, code="SP-1")
    with pytest.raises(ValidationError, match="cannot exceed pump_count"):
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            checked_on="2026-02-01",
            outcome="advisory",
            pumps_running=2,
            pumps_failed=1,
        )
    sewage_pumps.decommission_station(store, ACTOR, station["id"], note="retired")
    with pytest.raises(StateError) as excinfo:
        sewage_pumps.record_check(
            store,
            ACTOR,
            station["id"],
            checked_by_staff_id=staff,
            checked_on="2026-02-02",
            outcome="pass",
        )
    assert "cannot" not in str(excinfo.value)


def test_pallet_racking_derived_keys_and_report(clinic) -> None:
    store = clinic["store"]
    bay = pallet_racking.add_bay(store, ACTOR, code="PR-1")
    done = pallet_racking.record_check(
        store,
        ACTOR,
        bay["id"],
        checked_by_staff_id=clinic["attorney"]["id"],
        checked_on="2026-02-01",
        outcome="advisory",
        load_notice_ok=False,
    )
    assert done["status"] == "in_use"
    assert done["notice_missing"] is True
    assert done["lean_excessive"] is False
    report = pallet_racking.bay_report(store)
    assert report["available_pallet_positions"] == 24
    assert [e["code"] for e in report["notice_missing"]] == ["PR-1"]


def test_cross_field_check_precedes_later_metric_ranges(clinic) -> None:
    """Multi-fault precedence matches the pre-refactor interleaving."""
    from casebridge import lightning_protection

    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    system = lightning_protection.add_system(store, ACTOR, code="LP-1")
    with pytest.raises(ValidationError, match="cannot exceed conductors_tested"):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            inspected_on="2026-02-01",
            outcome="advisory",
            conductors_tested=1,
            conductors_failed=2,
            earth_resistance_ohms_x10=100001,
        )
    detector = gas_detectors.add_detector(store, ACTOR, code="GD-2")
    with pytest.raises(ValidationError, match="cannot exceed sensors_tested"):
        gas_detectors.record_calibration(
            store,
            ACTOR,
            detector["id"],
            calibrated_by_staff_id=staff,
            calibrated_on="2026-02-01",
            outcome="advisory",
            sensors_tested=1,
            sensors_failed=2,
            zero_drift_pct=101,
        )
