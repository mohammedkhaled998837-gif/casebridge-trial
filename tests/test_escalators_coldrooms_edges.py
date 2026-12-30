"""escalators coldrooms edges: escalators, pressure vessels, cold rooms, vehicle lifts."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    cold_rooms,
    csv_exports,
    escalators,
    observability,
    pressure_vessels,
    vehicle_lifts,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_escalator_isolation_and_reported_handrail(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    escalator = escalators.add_escalator(store, ACTOR, code="ESC-1", capacity_persons_h=5000)
    assert escalator["test_overdue"] is True
    with pytest.raises(RuleError):
        escalators.add_escalator(store, ACTOR, code="ESC-1")
    result = escalators.record_test(
        store,
        ACTOR,
        escalator["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        handrail_ok=False,
    )
    assert result["status"] == "in_use" and result["handrail_faulty"] is True
    result = escalators.record_test(
        store,
        ACTOR,
        escalator["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        brake_distance_cm=140,
    )
    assert result["status"] == "out_of_service" and result["brake_distance_excessive"] is True
    with pytest.raises(ValidationError):
        escalators.record_test(
            store,
            ACTOR,
            escalator["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            missing_comb_teeth=9,
        )
    result = escalators.record_test(
        store,
        ACTOR,
        escalator["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
    )
    assert result["status"] == "in_use"
    report = escalators.escalator_report(store, as_of="2026-01-08")
    assert report["available_capacity_persons_h"] == 5000
    assert len(escalators.list_tests(store, escalator_id=escalator["id"])) == 3


def test_pressure_vessel_pressure_and_nameplate(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    vessel = pressure_vessels.add_vessel(store, ACTOR, code="PV-1", design_pressure_bar=16)
    result = pressure_vessels.record_test(
        store,
        ACTOR,
        vessel["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        test_pressure_bar=16,
        nameplate_ok=False,
    )
    assert result["status"] == "in_use" and result["nameplate_faulty"] is True
    result = pressure_vessels.record_test(
        store,
        ACTOR,
        vessel["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        test_pressure_bar=12,
    )
    assert result["status"] == "out_of_service" and result["pressure_short"] is True
    report = pressure_vessels.vessel_report(store, as_of="2026-01-07")
    assert report["available_volume_litres"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        pressure_vessels.record_test(
            store,
            ACTOR,
            vessel["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_cold_room_pull_down_and_light(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    room = cold_rooms.add_cold_room(store, ACTOR, code="CR-1", storage_volume_m3=80)
    result = cold_rooms.record_test(
        store,
        ACTOR,
        room["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        light_ok=False,
    )
    assert result["status"] == "in_use" and result["light_faulty"] is True
    report = cold_rooms.cold_room_report(store, as_of="2026-01-06")
    assert report["available_storage_volume_m3"] == 80
    result = cold_rooms.record_test(
        store,
        ACTOR,
        room["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        compressor_ok=False,
        defects_detail="compressor tripping",
    )
    assert result["status"] == "out_of_service" and result["compressor_failed"] is True
    cold_rooms.decommission_cold_room(store, ACTOR, room["id"], note="retired")
    with pytest.raises(StateError):
        cold_rooms.record_test(
            store,
            ACTOR,
            room["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_vehicle_lift_wear_and_pad(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    lift = vehicle_lifts.add_vehicle_lift(store, ACTOR, code="VL-1")
    result = vehicle_lifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        pad_ok=False,
    )
    assert result["status"] == "in_use" and result["pad_faulty"] is True
    result = vehicle_lifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        arm_wear_pct=18,
    )
    assert result["status"] == "out_of_service" and result["arm_worn"] is True
    report = vehicle_lifts.vehicle_lift_report(store, as_of="2026-01-07")
    assert report["available_capacity_kg"] == 0


def test_escalators_coldrooms_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    escalator = escalators.add_escalator(
        store, ACTOR, code="ESC-9", location_detail="secret landing", last_test_on="2025-01-01"
    )
    escalators.record_test(
        store,
        ACTOR,
        escalator["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        emergency_stop_ok=False,
        defects_detail="stop switch dead",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "escalators" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 44
    assert health["escalators_out_of_service"] == 1
    assert health["escalator_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["escalators"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret landing" not in str([tuple(r) for r in rows])
