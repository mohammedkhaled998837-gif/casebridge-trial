"""ups aircon edges: UPS units, intruder alarms, aircon units, auto doors."""

import pytest
from conftest import CHOICES

from casebridge import (
    aircon_units,
    attention,
    automatic_doors,
    csv_exports,
    intruder_alarms,
    observability,
    ups_units,
)
from casebridge.errors import RuleError, StateError, ValidationError

ACTOR = "coordinator"


def test_ups_readiness_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = ups_units.add_ups(
        store, ACTOR, code="ups-1", runtime_target_min=30, battery_health_floor_pct=70
    )
    assert unit["test_overdue"] is True and unit["next_test_due_on"] is None
    with pytest.raises(RuleError):
        ups_units.add_ups(store, ACTOR, code="UPS-1", battery_health_floor_pct=70)
    with pytest.raises(ValidationError):
        ups_units.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-10",
        )
    with pytest.raises(ValidationError):
        ups_units.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            battery_health_pct=60,
        )
    with pytest.raises(ValidationError):
        ups_units.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            runtime_min=20,
        )
    unit = ups_units.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-10",
        battery_health_pct=65,
        runtime_min=40,
        defects_detail="battery ageing",
    )
    assert unit["status"] == "not_ready" and unit["battery_weak"] is True
    unit = ups_units.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-02-10",
        battery_health_pct=95,
        runtime_min=45,
    )
    assert unit["status"] == "ready" and unit["next_test_due_on"] == "2026-08-11"
    with pytest.raises(ValidationError):
        ups_units.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-02-01",
        )
    report = ups_units.ups_report(store, as_of="2026-02-11")
    assert report["ready_capacity_va"] == 3000 and report["not_ready"] == []
    assert len(ups_units.list_tests(store, ups_id=unit["id"])) == 2
    unit = ups_units.decommission_ups(store, ACTOR, unit["id"], note="replaced")
    assert unit["status"] == "decommissioned" and unit["test_overdue"] is False
    with pytest.raises(StateError):
        ups_units.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-03-01",
        )


def test_intruder_alarm_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    alarm = intruder_alarms.add_alarm(store, ACTOR, code="alm-1", zones=8)
    assert alarm["service_overdue"] is True
    with pytest.raises(ValidationError):
        intruder_alarms.record_test(
            store,
            ACTOR,
            alarm["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            zones_tested=8,
            zones_failed=1,
        )
    with pytest.raises(ValidationError):
        intruder_alarms.record_test(
            store,
            ACTOR,
            alarm["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            zones_tested=6,
        )
    with pytest.raises(ValidationError):
        intruder_alarms.record_test(
            store,
            ACTOR,
            alarm["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-10",
            zones_tested=4,
            zones_failed=5,
        )
    alarm = intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-10",
        zones_tested=8,
        zones_failed=2,
        signalling_ok=False,
        defects_detail="pir faults, signalling down",
    )
    assert alarm["status"] == "out_of_service" and alarm["latest_zones_failed"] == 2
    alarm = intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-20",
        zones_tested=6,
        defects_detail="two zones pending access",
    )
    assert alarm["status"] == "in_use" and alarm["zones_untested"] is True
    alarm = intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-02-01",
        zones_tested=8,
    )
    assert alarm["status"] == "in_use" and alarm["zones_untested"] is False
    report = intruder_alarms.alarm_report(store, as_of="2026-02-02")
    assert report["zones_in_use"] == 8 and report["out_of_service"] == []
    assert len(intruder_alarms.list_tests(store, alarm_id=alarm["id"])) == 3
    alarm = intruder_alarms.decommission_alarm(store, ACTOR, alarm["id"], note="panel replaced")
    assert alarm["status"] == "decommissioned"
    with pytest.raises(StateError):
        intruder_alarms.decommission_alarm(store, ACTOR, alarm["id"], note="again")


def test_aircon_cooling_verdict(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = aircon_units.add_aircon(store, ACTOR, code="ac-1", cooling_drop_floor_c_x10=50)
    assert unit["service_overdue"] is True and unit["latest_cooling_drop_c_x10"] is None
    with pytest.raises(ValidationError):
        aircon_units.record_service(
            store,
            ACTOR,
            unit["id"],
            serviced_by_staff_id=staff,
            outcome="pass",
            serviced_on="2026-01-10",
            supply_temp_c_x10=200,
            return_temp_c_x10=240,
        )
    with pytest.raises(ValidationError):
        aircon_units.record_service(
            store,
            ACTOR,
            unit["id"],
            serviced_by_staff_id=staff,
            outcome="pass",
            serviced_on="2026-01-10",
            condensate_clear=False,
        )
    with pytest.raises(ValidationError):
        aircon_units.record_service(
            store,
            ACTOR,
            unit["id"],
            serviced_by_staff_id=staff,
            outcome="advisory",
            serviced_on="2026-01-10",
            supply_temp_c_x10=250,
            return_temp_c_x10=240,
        )
    unit = aircon_units.record_service(
        store,
        ACTOR,
        unit["id"],
        serviced_by_staff_id=staff,
        outcome="advisory",
        serviced_on="2026-01-10",
        supply_temp_c_x10=210,
        return_temp_c_x10=240,
        defects_detail="weak cooling, gas check booked",
    )
    assert unit["status"] == "poor_cooling" and unit["latest_cooling_drop_c_x10"] == 30
    assert unit["cooling_weak"] is True
    unit = aircon_units.record_service(
        store,
        ACTOR,
        unit["id"],
        serviced_by_staff_id=staff,
        outcome="fail",
        serviced_on="2026-01-20",
        condensate_clear=False,
        defects_detail="condensate blocked, ceiling stain",
    )
    assert unit["status"] == "out_of_service"
    unit = aircon_units.record_service(
        store,
        ACTOR,
        unit["id"],
        serviced_by_staff_id=staff,
        outcome="pass",
        serviced_on="2026-02-01",
        supply_temp_c_x10=110,
        return_temp_c_x10=250,
    )
    assert unit["status"] == "in_use" and unit["latest_cooling_drop_c_x10"] == 140
    report = aircon_units.aircon_report(store, as_of="2026-02-02")
    assert report["cooling_kw_x10_in_use"] == 70 and report["poor_cooling"] == []
    services = aircon_units.list_services(store, unit_id=unit["id"])
    assert [s["cooling_drop_c_x10"] for s in services] == [30, 120, 140]
    unit = aircon_units.decommission_aircon(store, ACTOR, unit["id"], note="removed")
    assert unit["status"] == "decommissioned" and unit["cooling_weak"] is False


def test_automatic_door_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    door = automatic_doors.add_door(
        store, ACTOR, code="door-1", door_type="swing", closing_force_ceiling_n=150
    )
    assert door["check_overdue"] is True
    with pytest.raises(ValidationError):
        automatic_doors.record_check(
            store,
            ACTOR,
            door["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            closing_force_n=200,
        )
    with pytest.raises(ValidationError):
        automatic_doors.record_check(
            store,
            ACTOR,
            door["id"],
            checked_by_staff_id=staff,
            outcome="pass",
            checked_on="2026-01-10",
            sensor_ok=False,
        )
    door = automatic_doors.record_check(
        store,
        ACTOR,
        door["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-01-10",
        safety_edge_ok=False,
        closing_force_n=210,
        defects_detail="safety edge dead, force high",
    )
    assert door["status"] == "out_of_service" and door["force_high"] is True
    door = automatic_doors.record_check(
        store,
        ACTOR,
        door["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on="2026-01-20",
        closing_force_n=140,
    )
    assert door["status"] == "in_use" and door["force_high"] is False
    report = automatic_doors.door_report(store, as_of="2026-01-21")
    assert report["doors_in_use"] == 1 and report["out_of_service"] == []
    assert len(automatic_doors.list_checks(store, door_id=door["id"])) == 2
    assert len(automatic_doors.list_doors(store, door_type="swing")) == 1
    assert automatic_doors.list_doors(store, door_type="sliding") == []
    door = automatic_doors.decommission_door(store, ACTOR, door["id"], note="fixed shut")
    assert door["status"] == "decommissioned" and door["check_overdue"] is False


def test_ups_aircon_attention_health_exports(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = ups_units.add_ups(
        store, ACTOR, code="UPS-9", location_detail="server room", battery_health_floor_pct=70
    )
    ups_units.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-10",
        battery_health_pct=40,
        runtime_min=5,
        defects_detail="cells swollen",
    )
    alarm = intruder_alarms.add_alarm(store, ACTOR, code="ALM-9")
    intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-10",
        zones_tested=8,
        zones_failed=3,
        defects_detail="zone faults",
    )
    ac = aircon_units.add_aircon(store, ACTOR, code="AC-9", cooling_drop_floor_c_x10=50)
    aircon_units.record_service(
        store,
        ACTOR,
        ac["id"],
        serviced_by_staff_id=staff,
        outcome="advisory",
        serviced_on="2026-01-10",
        supply_temp_c_x10=220,
        return_temp_c_x10=240,
        defects_detail="weak",
    )
    door = automatic_doors.add_door(store, ACTOR, code="DOOR-9", closing_force_ceiling_n=150)
    automatic_doors.record_check(
        store,
        ACTOR,
        door["id"],
        checked_by_staff_id=staff,
        outcome="fail",
        checked_on="2026-01-10",
        sensor_ok=False,
        defects_detail="sensor dead",
    )
    items = attention.attention_report(store, as_of="2026-01-11", choices=CHOICES)["items"]
    areas = {(i["severity"], i["area"]) for i in items}
    assert ("high", "ups_units") in areas
    assert ("high", "intruder_alarms") in areas
    assert ("medium", "aircon_units") in areas
    assert ("high", "automatic_doors") in areas
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["ups_units_not_ready"] == 1
    assert health["intruder_alarms_out_of_service"] == 1
    assert health["aircon_poor_cooling"] == 1
    assert health["automatic_doors_out_of_service"] == 1
    metrics = observability.metrics_text(store)
    assert "casebridge_ups_units_not_ready" in metrics
    for name in (
        "ups_units",
        "ups_tests",
        "intruder_alarms",
        "aircon_services",
        "automatic_doors",
        "automatic_door_checks",
    ):
        columns, _sql = csv_exports.EXPORT_QUERIES[name]
        assert "location_detail" not in columns
        assert "defects_detail" not in columns
        assert "note" not in columns
