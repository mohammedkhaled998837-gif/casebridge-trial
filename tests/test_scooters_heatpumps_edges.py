"""scooters heatpumps edges: mobility scooters, hearing loops, softeners, heat pumps."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    csv_exports,
    hearing_loops,
    heat_pumps,
    mobility_scooters,
    observability,
    water_softeners,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_scooter_range_and_reported_light(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    scooter = mobility_scooters.add_mobility_scooter(store, ACTOR, code="SCOOTER-1", range_km=36)
    assert scooter["test_overdue"] is True
    with pytest.raises(RuleError):
        mobility_scooters.add_mobility_scooter(store, ACTOR, code="SCOOTER-1")
    result = mobility_scooters.record_test(
        store,
        ACTOR,
        scooter["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        light_ok=False,
    )
    assert result["status"] == "in_use" and result["light_faulty"] is True
    result = mobility_scooters.record_test(
        store,
        ACTOR,
        scooter["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        battery_range_km=12,
    )
    assert result["status"] == "out_of_service" and result["battery_range_low"] is True
    with pytest.raises(ValidationError):
        mobility_scooters.record_test(
            store,
            ACTOR,
            scooter["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            tyre_wear_pct=80,
        )
    result = mobility_scooters.record_test(
        store,
        ACTOR,
        scooter["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
    )
    assert result["status"] == "in_use"
    report = mobility_scooters.mobility_scooter_report(store, as_of="2026-01-08")
    assert report["available_range_km"] == 36
    assert len(mobility_scooters.list_tests(store, mobility_scooter_id=scooter["id"])) == 3


def test_hearing_loop_field_strength_and_noise(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    loop = hearing_loops.add_hearing_loop(store, ACTOR, code="LOOP-1", seats_covered=60)
    result = hearing_loops.record_test(
        store,
        ACTOR,
        loop["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        sign_ok=False,
    )
    assert result["status"] == "in_use" and result["sign_faulty"] is True
    result = hearing_loops.record_test(
        store,
        ACTOR,
        loop["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        background_noise_db=70,
    )
    assert result["status"] == "out_of_service"
    assert result["background_noise_excessive"] is True
    report = hearing_loops.hearing_loop_report(store, as_of="2026-01-07")
    assert report["available_seats_covered"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        hearing_loops.record_test(
            store,
            ACTOR,
            loop["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_water_softener_salt_and_hardness(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    softener = water_softeners.add_water_softener(
        store, ACTOR, code="SOFTENER-1", flow_litres_per_minute=40
    )
    result = water_softeners.record_test(
        store,
        ACTOR,
        softener["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    report = water_softeners.water_softener_report(store, as_of="2026-01-06")
    assert report["available_flow_litres_per_minute"] == 40
    result = water_softeners.record_test(
        store,
        ACTOR,
        softener["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        resin_tank_ok=False,
        defects_detail="resin tank cracked",
    )
    assert result["status"] == "out_of_service" and result["resin_tank_failed"] is True
    water_softeners.decommission_water_softener(store, ACTOR, softener["id"], note="retired")
    with pytest.raises(StateError):
        water_softeners.record_test(
            store,
            ACTOR,
            softener["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_heat_pump_cop_and_leak(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    pump = heat_pumps.add_heat_pump(store, ACTOR, code="HEATPUMP-1")
    result = heat_pumps.record_test(
        store,
        ACTOR,
        pump["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = heat_pumps.record_test(
        store,
        ACTOR,
        pump["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        refrigerant_leak_grams=200,
    )
    assert result["status"] == "out_of_service"
    assert result["refrigerant_leak_excessive"] is True
    report = heat_pumps.heat_pump_report(store, as_of="2026-01-07")
    assert report["available_heating_kw"] == 0


def test_scooters_heatpumps_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    scooter = mobility_scooters.add_mobility_scooter(
        store, ACTOR, code="SCOOTER-9", location_detail="secret store", last_test_on="2025-01-01"
    )
    mobility_scooters.record_test(
        store,
        ACTOR,
        scooter["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        brake_ok=False,
        defects_detail="brake cable snapped",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "mobility_scooters" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 50
    assert health["mobility_scooters_out_of_service"] == 1
    assert health["mobility_scooter_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["mobility_scooters"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret store" not in str([tuple(r) for r in rows])
