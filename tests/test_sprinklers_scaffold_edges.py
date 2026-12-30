"""sprinklers scaffold edges: fire sprinklers, pool plants, scaffold towers, welding sets."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    csv_exports,
    fire_sprinklers,
    observability,
    pool_plants,
    scaffold_towers,
    welding_sets,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_sprinkler_pressure_and_reported_gauge(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    sprinkler = fire_sprinklers.add_sprinkler(store, ACTOR, code="SPR-1", protected_area_m2=1200)
    assert sprinkler["test_overdue"] is True
    with pytest.raises(RuleError):
        fire_sprinklers.add_sprinkler(store, ACTOR, code="SPR-1")
    result = fire_sprinklers.record_test(
        store,
        ACTOR,
        sprinkler["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = fire_sprinklers.record_test(
        store,
        ACTOR,
        sprinkler["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        pressure_bar=3,
    )
    assert result["status"] == "out_of_service" and result["pressure_short"] is True
    with pytest.raises(ValidationError):
        fire_sprinklers.record_test(
            store,
            ACTOR,
            sprinkler["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            obstructed_heads=9,
        )
    result = fire_sprinklers.record_test(
        store,
        ACTOR,
        sprinkler["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
    )
    assert result["status"] == "in_use"
    report = fire_sprinklers.sprinkler_report(store, as_of="2026-01-08")
    assert report["available_protected_area_m2"] == 1200
    assert len(fire_sprinklers.list_tests(store, sprinkler_id=sprinkler["id"])) == 3


def test_pool_plant_chlorine_and_gauge(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    plant = pool_plants.add_pool_plant(store, ACTOR, code="POOL-1", pool_volume_m3=300)
    result = pool_plants.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        gauge_ok=False,
    )
    assert result["status"] == "in_use" and result["gauge_faulty"] is True
    result = pool_plants.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        free_chlorine_tenths=4,
    )
    assert result["status"] == "out_of_service" and result["chlorine_low"] is True
    report = pool_plants.pool_plant_report(store, as_of="2026-01-07")
    assert report["available_pool_volume_m3"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        pool_plants.record_test(
            store,
            ACTOR,
            plant["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_scaffold_tower_boards_and_tag(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tower = scaffold_towers.add_scaffold_tower(store, ACTOR, code="SCAF-1", rated_capacity_kg=600)
    result = scaffold_towers.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        load_test_kg=600,
        tag_ok=False,
    )
    assert result["status"] == "in_use" and result["tag_faulty"] is True
    report = scaffold_towers.scaffold_tower_report(store, as_of="2026-01-06")
    assert report["available_capacity_kg"] == 600
    result = scaffold_towers.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        guardrail_ok=False,
        defects_detail="guardrail bent",
    )
    assert result["status"] == "out_of_service" and result["guardrail_failed"] is True
    scaffold_towers.decommission_scaffold_tower(store, ACTOR, tower["id"], note="retired")
    with pytest.raises(StateError):
        scaffold_towers.record_test(
            store,
            ACTOR,
            tower["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_welding_set_insulation_and_display(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    welding = welding_sets.add_welding_set(store, ACTOR, code="WELD-1")
    result = welding_sets.record_test(
        store,
        ACTOR,
        welding["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = welding_sets.record_test(
        store,
        ACTOR,
        welding["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        damaged_cables=2,
    )
    assert result["status"] == "out_of_service"
    assert result["cable_damage_excessive"] is True
    report = welding_sets.welding_set_report(store, as_of="2026-01-07")
    assert report["available_current_a"] == 0


def test_sprinklers_scaffold_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    sprinkler = fire_sprinklers.add_sprinkler(
        store, ACTOR, code="SPR-9", location_detail="secret riser", last_test_on="2025-01-01"
    )
    fire_sprinklers.record_test(
        store,
        ACTOR,
        sprinkler["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        pump_ok=False,
        defects_detail="pump seized",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "fire_sprinklers" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 50
    assert health["fire_sprinklers_out_of_service"] == 1
    assert health["sprinkler_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["fire_sprinklers"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret riser" not in str([tuple(r) for r in rows])
