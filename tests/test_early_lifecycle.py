"""Rounds 26-28 lifecycle bodies derive from spec plus domain hooks.

These domains predate the plain test shape: judged no-outcome events,
retire instead of decommission, readiness statuses and expiry dates.
The engine derives their seven lifecycle bodies from the registry
specs; the tests below pin the registry facts and the judged,
cross-field and ready-flag behaviour the hooks own.
"""

from __future__ import annotations

from datetime import date

import pytest

from casebridge import (
    aircon_units,
    automatic_doors,
    cctv_cameras,
    defibrillators,
    equipment_specs_generators_ev_chargers,
    equipment_specs_lifts_boilers,
    equipment_specs_ups_intruder_alarms,
    ev_chargers,
    generators,
    heating,
    intruder_alarms,
    kitchen_fridges,
    lifts,
    solar_arrays,
    ups_units,
)
from casebridge.errors import StateError, ValidationError

ACTOR = "coordinator"
REGISTRIES = (
    equipment_specs_lifts_boilers.SPECS,
    equipment_specs_generators_ev_chargers.SPECS,
    equipment_specs_ups_intruder_alarms.SPECS,
)


def test_early_registries_declare_lifecycle_facts() -> None:
    for specs in REGISTRIES:
        assert len(specs) == 4
        for spec in specs:
            assert len(spec.field_ranges) == len(spec.fields)
            assert len(spec.metric_ranges) == len(spec.metrics)
            assert spec.terminal_status in spec.statuses
            assert spec.sound_status in spec.statuses
            assert spec.unsound_status in spec.statuses
            for name, choices in spec.text_choices:
                assert name in dict(spec.text_fields)
                assert choices


def test_keyword_item_id_records(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    lift = lifts.add_lift(store, ACTOR, code="LI-1")
    done = lifts.record_service(
        store,
        ACTOR,
        lift_id=lift["id"],
        serviced_by_staff_id=staff,
        outcome="pass",
        serviced_on="2026-02-01",
    )
    assert done["status"] == "in_use"
    fridge = kitchen_fridges.add_fridge(
        store, ACTOR, code="FR-1", kind="freezer", target_max_c_x10=-180
    )
    assert fridge["target_max_c_x10"] == -180
    done = kitchen_fridges.record_log(
        store,
        ACTOR,
        fridge_id=fridge["id"],
        recorded_by_staff_id=staff,
        temp_c_x10=-190,
        recorded_on="2026-02-01",
    )
    assert done["warm"] is False
    unit = aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=50)
    done = aircon_units.record_service(
        store,
        ACTOR,
        unit_id=unit["id"],
        serviced_by_staff_id=staff,
        outcome="pass",
        serviced_on="2026-02-01",
    )
    assert done["status"] == "in_use"


def test_judged_verdicts_and_detail_rules(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    boiler = heating.add_boiler(store, ACTOR, code="BO-1")
    with pytest.raises(ValidationError, match="unsafe check requires an action"):
        heating.record_check(
            store,
            ACTOR,
            boiler["id"],
            checked_by_staff_id=staff,
            flow_temp_c=90,
            pressure_bar_x10=15,
            checked_on="2026-02-01",
        )
    done = heating.record_check(
        store,
        ACTOR,
        boiler["id"],
        checked_by_staff_id=staff,
        flow_temp_c=80,
        pressure_bar_x10=15,
        checked_on="2026-02-01",
    )
    assert done["verdict"] == "caution"
    assert done["status"] == "in_use"
    camera = cctv_cameras.add_camera(store, ACTOR, code="CA-1")
    done = cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=staff,
        checked_on="2026-02-01",
        retention_days_observed=10,
    )
    assert done["latest_verdict"] == "short_retention"
    assert done["retention_short"] is True
    array = solar_arrays.add_array(
        store, ACTOR, code="SO-1", fault_ratio_pct=50, underperforming_ratio_pct=80
    )
    done = solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=staff,
        generation_kwh_x10=700,
        expected_kwh_x10=1000,
        recorded_on="2026-02-01",
    )
    assert done["latest_verdict"] == "underperforming"
    assert done["total_generation_kwh"] == 70.0


def test_cross_field_precedence(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    alarm = intruder_alarms.add_alarm(store, ACTOR, code="IA-1", zones=6)
    # Cross-field zones check fires before the fail-detail rule.
    with pytest.raises(ValidationError, match="zones_failed cannot exceed"):
        intruder_alarms.record_test(
            store,
            ACTOR,
            alarm["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-02-01",
            zones_tested=4,
            zones_failed=5,
        )
    unit = aircon_units.add_aircon(store, ACTOR, code="AC-2", cooling_drop_floor_c_x10=50)
    with pytest.raises(ValidationError, match="return temperature cannot be below"):
        aircon_units.record_service(
            store,
            ACTOR,
            unit["id"],
            serviced_by_staff_id=staff,
            outcome="fail",
            serviced_on="2026-02-01",
            supply_temp_c_x10=250,
            return_temp_c_x10=240,
        )


def test_defibrillator_ready_flag_and_attention_rule(clinic, monkeypatch) -> None:
    # The scenario stands on 2026-02-02 (the report day below);
    # readiness derives from that day, not the real calendar day,
    # so pin every today source the detail path reads.
    from casebridge import equipment_engine, equipment_lifecycle

    class _ScenarioDate(date):
        @classmethod
        def today(cls):
            return date(2026, 2, 2)

    monkeypatch.setattr(equipment_engine, "date", _ScenarioDate)
    monkeypatch.setattr(equipment_lifecycle, "date", _ScenarioDate)
    monkeypatch.setattr(defibrillators, "date", _ScenarioDate)
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    unit = defibrillators.add_defibrillator(
        store,
        ACTOR,
        code="DE-1",
        check_interval_days=30,
        pads_expire_on="2027-01-01",
        battery_expire_on="2027-01-01",
    )
    assert unit["status"] == "not_ready"
    assert unit["ready"] is False
    done = defibrillators.record_check(
        store,
        ACTOR,
        unit["id"],
        checked_by_staff_id=staff,
        self_test="pass",
        checked_on="2026-02-01",
    )
    assert done["ready"] is True
    assert done["status"] == "ready"
    report = defibrillators.defibrillator_report(store, as_of="2026-02-02")
    assert report["not_ready"] == []
    # A problem check needs findings even on a pass self-test.
    with pytest.raises(ValidationError, match="problem check requires a findings"):
        defibrillators.record_check(
            store,
            ACTOR,
            unit["id"],
            checked_by_staff_id=staff,
            self_test="pass",
            pads_present=False,
            checked_on="2026-02-03",
        )


def test_retire_and_terminal_errors(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    fridge = kitchen_fridges.add_fridge(store, ACTOR, code="FR-2", target_max_c_x10=50)
    retired = kitchen_fridges.retire_fridge(store, ACTOR, fridge["id"], note="end of life")
    assert retired["status"] == "retired"
    with pytest.raises(StateError, match="already retired"):
        kitchen_fridges.retire_fridge(store, ACTOR, fridge["id"], note="again")
    with pytest.raises(StateError, match="is retired; cannot log"):
        kitchen_fridges.record_log(
            store,
            ACTOR,
            fridge["id"],
            recorded_by_staff_id=staff,
            temp_c_x10=40,
            recorded_on="2026-02-01",
        )


def test_report_aggregates(clinic) -> None:
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    charger = ev_chargers.add_charger(store, ACTOR, code="EV-1", power_kw_x10=220)
    ev_chargers.record_inspection(
        store,
        ACTOR,
        charger["id"],
        inspected_by_staff_id=staff,
        outcome="pass",
        inspected_on="2026-02-01",
    )
    assert ev_chargers.charger_report(store, as_of="2026-02-02")["available_kw"] == 22.0
    gen = generators.add_generator(store, ACTOR, code="GE-1")
    generators.record_test(
        store,
        ACTOR,
        gen["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-02-01",
        fuel_pct=20,
    )
    report = generators.generator_report(store, as_of="2026-02-02")
    assert [e["code"] for e in report["fuel_low"]] == ["GE-1"]
    assert report["advisory"] == []
    ups = ups_units.add_ups(
        store, ACTOR, code="UP-1", capacity_va=3000, battery_health_floor_pct=70
    )
    ups_units.record_test(
        store, ACTOR, ups["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-02-01"
    )
    assert ups_units.ups_report(store, as_of="2026-02-02")["ready_capacity_va"] == 3000
    door = automatic_doors.add_door(store, ACTOR, code="DO-1", closing_force_ceiling_n=150)
    automatic_doors.record_check(
        store, ACTOR, door["id"], checked_by_staff_id=staff, outcome="pass", checked_on="2026-02-01"
    )
    assert automatic_doors.door_report(store, as_of="2026-02-02")["doors_in_use"] == 1


def test_fridge_detail_multiple_values_precedes_as_of(clinic) -> None:
    # Reviewer finding: duplicate id is reported before unexpected as_of,
    # matching the hand-written signature binding order.
    store = clinic["store"]
    fridge = kitchen_fridges.add_fridge(store, ACTOR, code="FR-3", target_max_c_x10=50)
    with pytest.raises(TypeError, match="multiple values for argument 'fridge_id'"):
        kitchen_fridges.fridge_detail(
            store.conn, fridge["id"], fridge_id=fridge["id"], as_of=date(2026, 2, 1)
        )
