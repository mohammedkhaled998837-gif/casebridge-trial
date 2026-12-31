"""lightning compressors edges: lightning, compressors, fuel tanks, showers."""

import pytest
from conftest import CHOICES

from casebridge import (
    air_compressors,
    attention,
    csv_exports,
    emergency_showers,
    fuel_tanks,
    lightning_protection,
    observability,
)
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_lightning_isolation_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    system = lightning_protection.add_system(store, ACTOR, code="lps-1", down_conductors=4)
    assert system["inspection_overdue"] is True and system["next_inspection_due_on"] is None
    with pytest.raises(RuleError):
        lightning_protection.add_system(store, ACTOR, code="LPS-1")
    with pytest.raises(ValidationError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="fail",
            inspected_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-10",
            conductors_tested=3,
        )
    with pytest.raises(ValidationError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-10",
            earth_resistance_ohms_x10=150,
        )
    with pytest.raises(ValidationError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="advisory",
            inspected_on="2026-01-10",
            conductors_tested=2,
            conductors_failed=3,
        )
    system = lightning_protection.record_inspection(
        store,
        ACTOR,
        system["id"],
        inspected_by_staff_id=staff,
        outcome="advisory",
        inspected_on="2026-01-10",
        conductors_tested=4,
        earth_resistance_ohms_x10=180,
        surge_ok=False,
        defects_detail="earth rod corroded",
    )
    assert system["status"] == "out_of_service" and system["earth_high"] is True
    assert system["surge_unprotected"] is True
    system = lightning_protection.record_inspection(
        store,
        ACTOR,
        system["id"],
        inspected_by_staff_id=staff,
        outcome="pass",
        inspected_on="2026-02-10",
        earth_resistance_ohms_x10=60,
    )
    assert system["status"] == "in_use" and system["next_inspection_due_on"] == "2027-02-10"
    with pytest.raises(ValidationError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-02-01",
        )
    report = lightning_protection.lightning_report(store, as_of="2026-02-11")
    assert report["out_of_service"] == [] and report["earth_high"] == []
    assert len(lightning_protection.list_inspections(store, system_id=system["id"])) == 2
    system = lightning_protection.decommission_system(
        store, ACTOR, system["id"], note="building demolished"
    )
    assert system["status"] == "decommissioned" and system["inspection_overdue"] is False
    with pytest.raises(StateError):
        lightning_protection.record_inspection(
            store,
            ACTOR,
            system["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-03-01",
        )


def test_compressor_examination_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = air_compressors.add_compressor(store, ACTOR, code="cmp-1", max_pressure_bar_x10=100)
    assert unit["examination_overdue"] is True
    with pytest.raises(ValidationError):
        air_compressors.record_examination(
            store,
            ACTOR,
            unit["id"],
            examined_by_staff_id=staff,
            outcome="pass",
            examined_on="2026-01-10",
            working_pressure_bar_x10=120,
        )
    with pytest.raises(ValidationError):
        air_compressors.record_examination(
            store,
            ACTOR,
            unit["id"],
            examined_by_staff_id=staff,
            outcome="pass",
            examined_on="2026-01-10",
            relief_valve_ok=False,
        )
    unit = air_compressors.record_examination(
        store,
        ACTOR,
        unit["id"],
        examined_by_staff_id=staff,
        outcome="advisory",
        examined_on="2026-01-10",
        working_pressure_bar_x10=80,
        pressure_gauge_ok=False,
        drain_ok=False,
        defects_detail="gauge sticking",
    )
    assert unit["status"] == "in_use" and unit["gauge_faulty"] is True
    assert unit["drain_blocked"] is True
    unit = air_compressors.record_examination(
        store,
        ACTOR,
        unit["id"],
        examined_by_staff_id=staff,
        outcome="fail",
        examined_on="2026-01-20",
        working_pressure_bar_x10=115,
        relief_valve_ok=False,
        defects_detail="relief valve seized",
    )
    assert unit["status"] == "out_of_service" and unit["overpressure"] is True
    assert unit["relief_valve_failed"] is True
    unit = air_compressors.record_examination(
        store,
        ACTOR,
        unit["id"],
        examined_by_staff_id=staff,
        outcome="pass",
        examined_on="2026-02-01",
        working_pressure_bar_x10=85,
    )
    assert unit["status"] == "in_use" and unit["next_examination_due_on"] == "2027-02-01"
    report = air_compressors.compressor_report(store, as_of="2026-02-02")
    assert report["in_use_receiver_litres"] == 500 and report["out_of_service"] == []
    assert len(air_compressors.list_examinations(store, compressor_id=unit["id"])) == 3
    unit = air_compressors.decommission_compressor(store, ACTOR, unit["id"], note="replaced")
    assert unit["status"] == "decommissioned"
    with pytest.raises(StateError):
        air_compressors.decommission_compressor(store, ACTOR, unit["id"], note="again")


def test_fuel_tank_bund_and_reserve(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tank = fuel_tanks.add_tank(
        store, ACTOR, code="tank-1", capacity_litres=5000, bund_capacity_litres=5000, reserve_pct=20
    )
    assert tank["required_bund_litres"] == 5500 and tank["bund_adequate"] is False
    assert tank["inspection_overdue"] is True
    with pytest.raises(ValidationError):
        fuel_tanks.add_tank(store, ACTOR, code="tank-2", fuel_type="avgas")
    with pytest.raises(ValidationError):
        fuel_tanks.record_inspection(
            store,
            ACTOR,
            tank["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-10",
            leak_detected=True,
        )
    tank = fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=staff,
        outcome="advisory",
        inspected_on="2026-01-10",
        level_pct=15,
        defects_detail="level near reserve",
    )
    assert tank["status"] == "in_use" and tank["low_fuel"] is True
    assert tank["latest_level_litres"] == 750
    tank = fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=staff,
        outcome="fail",
        inspected_on="2026-01-20",
        level_pct=14,
        leak_detected=True,
        bund_contaminated=True,
        defects_detail="valve weeping into bund",
    )
    assert tank["status"] == "out_of_service" and tank["leak_detected"] is True
    tank = fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=staff,
        outcome="pass",
        inspected_on="2026-02-01",
        level_pct=90,
    )
    assert tank["status"] == "in_use" and tank["low_fuel"] is False
    report = fuel_tanks.fuel_tank_report(store, as_of="2026-02-02")
    assert len(report["bund_inadequate"]) == 1 and report["stored_litres"] == 4500
    assert len(fuel_tanks.list_tanks(store, fuel_type="diesel")) == 1
    assert len(fuel_tanks.list_inspections(store, tank_id=tank["id"])) == 3
    tank = fuel_tanks.decommission_tank(store, ACTOR, tank["id"], note="emptied and removed")
    assert tank["status"] == "decommissioned"
    with pytest.raises(StateError):
        fuel_tanks.record_inspection(
            store,
            ACTOR,
            tank["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-03-01",
        )


def test_emergency_shower_flow_verdict(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = emergency_showers.add_shower(store, ACTOR, code="shw-1")
    assert unit["check_overdue"] is True and unit["next_check_due_on"] is None
    with pytest.raises(ValidationError):
        emergency_showers.record_check(
            store,
            ACTOR,
            unit["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-05",
            shower_flow_x10=600,
        )
    with pytest.raises(ValidationError):
        emergency_showers.record_check(
            store,
            ACTOR,
            unit["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-05",
            water_temp_c_x10=450,
        )
    with pytest.raises(ValidationError):
        emergency_showers.record_check(
            store,
            ACTOR,
            unit["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-05",
            access_clear=False,
        )
    unit = emergency_showers.record_check(
        store,
        ACTOR,
        unit["id"],
        checked_by_staff_id=staff,
        outcome="advisory",
        checked_on="2026-01-05",
        water_temp_c_x10=120,
        defects_detail="water cold",
    )
    assert unit["status"] == "in_use" and unit["temp_out_of_band"] is True
    unit = emergency_showers.record_check(
        store,
        ACTOR,
        unit["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-01-12",
        shower_flow_x10=500,
        eyewash_flow_x10=10,
        access_clear=False,
        defects_detail="pallets blocking access, flow weak",
    )
    assert unit["status"] == "out_of_service" and unit["flow_low"] is True
    assert unit["access_blocked"] is True
    unit = emergency_showers.record_check(
        store, ACTOR, unit["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-01-19"
    )
    assert unit["status"] == "in_use" and unit["next_check_due_on"] == "2026-01-26"
    report = emergency_showers.shower_report(store, as_of="2026-01-20")
    assert report["out_of_service"] == [] and report["flow_low"] == []
    assert len(emergency_showers.list_checks(store, shower_id=unit["id"])) == 3
    unit = emergency_showers.decommission_shower(store, ACTOR, unit["id"], note="lab closed")
    assert unit["status"] == "decommissioned" and unit["check_overdue"] is False
    with pytest.raises(StateError):
        emergency_showers.decommission_shower(store, ACTOR, unit["id"], note="again")


def test_lightning_compressors_attention_csv_and_health(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    system = lightning_protection.add_system(store, ACTOR, code="LPS-9")
    lightning_protection.record_inspection(
        store,
        ACTOR,
        system["id"],
        inspected_by_staff_id=staff,
        outcome="fail",
        inspected_on="2026-01-10",
        conductors_failed=1,
        defects_detail="conductor severed",
    )
    tank = fuel_tanks.add_tank(
        store, ACTOR, code="TANK-9", capacity_litres=1000, bund_capacity_litres=900
    )
    fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=staff,
        outcome="advisory",
        inspected_on="2026-01-10",
        level_pct=10,
        defects_detail="low",
    )
    shower = emergency_showers.add_shower(store, ACTOR, code="SHW-9")
    emergency_showers.record_check(
        store,
        ACTOR,
        shower["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-01-05",
    )
    items = attention.attention_report(store, as_of="2026-02-01", choices=CHOICES)["items"]
    areas = {(i["severity"], i["area"]) for i in items}
    assert ("high", "lightning_systems") in areas
    assert ("medium", "fuel_tanks") in areas
    assert ("medium", "emergency_showers") in areas
    for table in (
        "lightning_systems",
        "lightning_inspections",
        "air_compressors",
        "compressor_examinations",
        "fuel_tanks",
        "fuel_tank_inspections",
        "emergency_showers",
        "emergency_shower_checks",
    ):
        columns, _query = csv_exports.EXPORT_QUERIES[table]
        assert "location_detail" not in columns and "defects_detail" not in columns
        assert "note" not in columns
    health = observability.health(store)
    assert health["lightning_systems_out_of_service"] == 1
    assert health["fuel_tank_bund_inadequate"] == 1
    assert health["emergency_shower_check_overdue"] >= 1
    assert health["schema_version"] == 51
