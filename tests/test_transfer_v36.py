"""Schema v36 export/import round trip and pre-v36 bundle import."""

from casebridge import fire_sprinklers, pool_plants, scaffold_towers, transfer, welding_sets
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND35_TABLES = (
    "fire_sprinklers",
    "sprinkler_tests",
    "pool_plants",
    "pool_plant_tests",
    "scaffold_towers",
    "scaffold_tower_tests",
    "welding_sets",
    "welding_set_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    sprinkler = fire_sprinklers.add_sprinkler(store, ACTOR, code="SPR-1")
    fire_sprinklers.record_test(
        store,
        ACTOR,
        sprinkler["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    plant = pool_plants.add_pool_plant(store, ACTOR, code="POOL-1")
    pool_plants.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    tower = scaffold_towers.add_scaffold_tower(store, ACTOR, code="SCAF-1")
    scaffold_towers.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    welding = welding_sets.add_welding_set(store, ACTOR, code="WELD-1")
    welding_sets.record_test(
        store,
        ACTOR,
        welding["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v36_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 46
    for table in ROUND35_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND35_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = fire_sprinklers.sprinkler_report(target)
        assert report["fire_sprinklers"][0]["latest_outcome"] == "pass"
        assert pool_plants.pool_plant_report(target)["pool_plants"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v35_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 35
    for table in ROUND35_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v35.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert fire_sprinklers.sprinkler_report(target)["fire_sprinklers"] == []
        assert welding_sets.welding_set_report(target)["welding_sets"] == []
    finally:
        target.close()
