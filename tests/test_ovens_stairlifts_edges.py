"""ovens stairlifts edges: commercial ovens, ice machines, stairlifts, cradles."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    commercial_ovens,
    csv_exports,
    ice_machines,
    observability,
    stairlifts,
    window_cradles,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_oven_temperature_and_reported_display(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    oven = commercial_ovens.add_commercial_oven(store, ACTOR, code="OVEN-1", trays=12)
    assert oven["test_overdue"] is True
    with pytest.raises(RuleError):
        commercial_ovens.add_commercial_oven(store, ACTOR, code="OVEN-1")
    result = commercial_ovens.record_test(
        store,
        ACTOR,
        oven["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = commercial_ovens.record_test(
        store,
        ACTOR,
        oven["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        oven_temp_c=150,
    )
    assert result["status"] == "out_of_service" and result["oven_temp_low"] is True
    with pytest.raises(ValidationError):
        commercial_ovens.record_test(
            store,
            ACTOR,
            oven["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            temp_deviation_c=40,
        )
    result = commercial_ovens.record_test(
        store, ACTOR, oven["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-01-07"
    )
    assert result["status"] == "in_use"
    report = commercial_ovens.commercial_oven_report(store, as_of="2026-01-08")
    assert report["available_trays"] == 12
    assert len(commercial_ovens.list_tests(store, commercial_oven_id=oven["id"])) == 3


def test_ice_machine_output_and_scale(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    machine = ice_machines.add_ice_machine(store, ACTOR, code="ICE-1", output_kg_per_day=80)
    result = ice_machines.record_test(
        store,
        ACTOR,
        machine["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = ice_machines.record_test(
        store,
        ACTOR,
        machine["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        scale_buildup_pct=60,
    )
    assert result["status"] == "out_of_service"
    assert result["scale_buildup_excessive"] is True
    report = ice_machines.ice_machine_report(store, as_of="2026-01-07")
    assert report["available_output_kg_per_day"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        ice_machines.record_test(
            store,
            ACTOR,
            machine["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_stairlift_travel_time_and_call_button(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    lift = stairlifts.add_stairlift(store, ACTOR, code="STAIR-1", capacity_kg=150)
    result = stairlifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        call_button_ok=False,
    )
    assert result["status"] == "in_use" and result["call_button_faulty"] is True
    report = stairlifts.stairlift_report(store, as_of="2026-01-06")
    assert report["available_capacity_kg"] == 150
    result = stairlifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        brake_ok=False,
        defects_detail="brake does not hold on rail",
    )
    assert result["status"] == "out_of_service" and result["brake_failed"] is True
    stairlifts.decommission_stairlift(store, ACTOR, lift["id"], note="retired")
    with pytest.raises(StateError):
        stairlifts.record_test(
            store,
            ACTOR,
            lift["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_window_cradle_load_test_and_strands(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    cradle = window_cradles.add_window_cradle(store, ACTOR, code="CRADLE-1")
    result = window_cradles.record_test(
        store,
        ACTOR,
        cradle["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        beacon_ok=False,
    )
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    result = window_cradles.record_test(
        store,
        ACTOR,
        cradle["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        damaged_strands=9,
    )
    assert result["status"] == "out_of_service"
    assert result["strand_damage_excessive"] is True
    report = window_cradles.window_cradle_report(store, as_of="2026-01-07")
    assert report["available_platform_length_mm"] == 0


def test_ovens_stairlifts_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    oven = commercial_ovens.add_commercial_oven(
        store, ACTOR, code="OVEN-9", location_detail="secret kitchen", last_test_on="2025-01-01"
    )
    commercial_ovens.record_test(
        store,
        ACTOR,
        oven["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        thermostat_ok=False,
        defects_detail="thermostat stuck open",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "commercial_ovens" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 50
    assert health["commercial_ovens_out_of_service"] == 1
    assert health["commercial_oven_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["commercial_ovens"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret kitchen" not in str([tuple(r) for r in rows])
