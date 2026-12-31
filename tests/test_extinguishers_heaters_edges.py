"""extinguishers heaters edges: fire extinguishers, water heaters, tail lifts, extraction hoods."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    csv_exports,
    extraction_hoods,
    fire_extinguishers,
    observability,
    tail_lifts,
    water_heaters,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_extinguisher_pressure_and_reported_gauge(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    extinguisher = fire_extinguishers.add_extinguisher(store, ACTOR, code="EXT-1", capacity_kg=9)
    assert extinguisher["test_overdue"] is True
    with pytest.raises(RuleError):
        fire_extinguishers.add_extinguisher(store, ACTOR, code="EXT-1")
    result = fire_extinguishers.record_test(
        store,
        ACTOR,
        extinguisher["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = fire_extinguishers.record_test(
        store,
        ACTOR,
        extinguisher["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        pressure_tenths_bar=30,
    )
    assert result["status"] == "out_of_service" and result["pressure_short"] is True
    with pytest.raises(ValidationError):
        fire_extinguishers.record_test(
            store,
            ACTOR,
            extinguisher["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            damaged_parts=9,
        )
    result = fire_extinguishers.record_test(
        store,
        ACTOR,
        extinguisher["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
    )
    assert result["status"] == "in_use"
    report = fire_extinguishers.extinguisher_report(store, as_of="2026-01-08")
    assert report["available_capacity_kg"] == 9
    assert len(fire_extinguishers.list_tests(store, extinguisher_id=extinguisher["id"])) == 3


def test_water_heater_temperature_and_gauge(clinic, uk_limits):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    plant = water_heaters.add_water_heater(store, ACTOR, code="HEAT-1", capacity_litres=300)
    result = water_heaters.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = water_heaters.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        stored_temp_c=40,
    )
    assert result["status"] == "out_of_service" and result["stored_temp_low"] is True
    report = water_heaters.water_heater_report(store, as_of="2026-01-07")
    assert report["available_capacity_litres"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        water_heaters.record_test(
            store,
            ACTOR,
            plant["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_tail_lift_damage_and_beacon(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tower = tail_lifts.add_tail_lift(store, ACTOR, code="TAIL-1", rated_capacity_kg=600)
    result = tail_lifts.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        load_test_kg=600,
        beacon_ok=False,
    )
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    report = tail_lifts.tail_lift_report(store, as_of="2026-01-06")
    assert report["available_capacity_kg"] == 600
    result = tail_lifts.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        hydraulic_ok=False,
        defects_detail="hydraulic hose burst",
    )
    assert result["status"] == "out_of_service" and result["hydraulic_failed"] is True
    tail_lifts.decommission_tail_lift(store, ACTOR, tower["id"], note="retired")
    with pytest.raises(StateError):
        tail_lifts.record_test(
            store,
            ACTOR,
            tower["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_extraction_hood_face_velocity_and_light(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    hood = extraction_hoods.add_extraction_hood(store, ACTOR, code="HOOD-1")
    result = extraction_hoods.record_test(
        store,
        ACTOR,
        hood["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        light_ok=False,
    )
    assert result["status"] == "in_use" and result["light_faulty"] is True
    result = extraction_hoods.record_test(
        store,
        ACTOR,
        hood["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        blocked_filter_pct=40,
    )
    assert result["status"] == "out_of_service"
    assert result["filter_blockage_excessive"] is True
    report = extraction_hoods.extraction_hood_report(store, as_of="2026-01-07")
    assert report["available_hood_width_mm"] == 0


def test_extinguishers_heaters_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    extinguisher = fire_extinguishers.add_extinguisher(
        store, ACTOR, code="EXT-9", location_detail="secret riser", last_test_on="2025-01-01"
    )
    fire_extinguishers.record_test(
        store,
        ACTOR,
        extinguisher["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        hose_ok=False,
        defects_detail="hose split",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "fire_extinguishers" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["fire_extinguishers_out_of_service"] == 1
    assert health["extinguisher_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["fire_extinguishers"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret riser" not in str([tuple(r) for r in rows])
