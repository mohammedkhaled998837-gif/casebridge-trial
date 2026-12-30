"""rainwater washers edges: rainwater tanks, pressure washers, dehumidifiers, coolers."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    csv_exports,
    dehumidifiers,
    observability,
    pressure_washers,
    rainwater_tanks,
    water_coolers,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_rainwater_tank_level_and_reported_gauge(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tank = rainwater_tanks.add_rainwater_tank(store, ACTOR, code="TANK-1", capacity_litres=8000)
    assert tank["test_overdue"] is True
    with pytest.raises(RuleError):
        rainwater_tanks.add_rainwater_tank(store, ACTOR, code="TANK-1")
    result = rainwater_tanks.record_test(
        store,
        ACTOR,
        tank["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = rainwater_tanks.record_test(
        store,
        ACTOR,
        tank["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        stored_level_litres=400,
    )
    assert result["status"] == "out_of_service" and result["stored_level_low"] is True
    with pytest.raises(ValidationError):
        rainwater_tanks.record_test(
            store,
            ACTOR,
            tank["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            filter_blockage_pct=80,
        )
    result = rainwater_tanks.record_test(
        store, ACTOR, tank["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-01-07"
    )
    assert result["status"] == "in_use"
    report = rainwater_tanks.rainwater_tank_report(store, as_of="2026-01-08")
    assert report["available_capacity_litres"] == 8000
    assert len(rainwater_tanks.list_tests(store, rainwater_tank_id=tank["id"])) == 3


def test_pressure_washer_pressure_and_hose_damage(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    washer = pressure_washers.add_pressure_washer(
        store, ACTOR, code="WASHER-1", flow_litres_per_minute=15
    )
    result = pressure_washers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = pressure_washers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        hose_damage_count=5,
    )
    assert result["status"] == "out_of_service"
    assert result["hose_damage_excessive"] is True
    report = pressure_washers.pressure_washer_report(store, as_of="2026-01-07")
    assert report["available_flow_litres_per_minute"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        pressure_washers.record_test(
            store,
            ACTOR,
            washer["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_dehumidifier_extraction_and_tank_level(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    unit = dehumidifiers.add_dehumidifier(
        store, ACTOR, code="DEHUM-1", extraction_litres_per_day=30
    )
    result = dehumidifiers.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    report = dehumidifiers.dehumidifier_report(store, as_of="2026-01-06")
    assert report["available_extraction_litres_per_day"] == 30
    result = dehumidifiers.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        compressor_ok=False,
        defects_detail="compressor seized",
    )
    assert result["status"] == "out_of_service" and result["compressor_failed"] is True
    dehumidifiers.decommission_dehumidifier(store, ACTOR, unit["id"], note="retired")
    with pytest.raises(StateError):
        dehumidifiers.record_test(
            store,
            ACTOR,
            unit["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_water_cooler_flow_and_outlet_temp(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    cooler = water_coolers.add_water_cooler(store, ACTOR, code="COOLER-1")
    result = water_coolers.record_test(
        store,
        ACTOR,
        cooler["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = water_coolers.record_test(
        store,
        ACTOR,
        cooler["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        outlet_temp_c=20,
    )
    assert result["status"] == "out_of_service"
    assert result["outlet_temp_excessive"] is True
    report = water_coolers.water_cooler_report(store, as_of="2026-01-07")
    assert report["available_flow_litres_per_hour"] == 0


def test_rainwater_washers_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tank = rainwater_tanks.add_rainwater_tank(
        store, ACTOR, code="TANK-9", location_detail="secret yard", last_test_on="2025-01-01"
    )
    rainwater_tanks.record_test(
        store,
        ACTOR,
        tank["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        pump_ok=False,
        defects_detail="pump motor burnt out",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "rainwater_tanks" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 50
    assert health["rainwater_tanks_out_of_service"] == 1
    assert health["rainwater_tank_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["rainwater_tanks"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret yard" not in str([tuple(r) for r in rows])
