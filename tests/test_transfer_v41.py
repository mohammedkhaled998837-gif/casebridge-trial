"""Schema v41 export/import round trip and pre-v41 bundle import."""

from casebridge import dehumidifiers, pressure_washers, rainwater_tanks, transfer, water_coolers
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND40_TABLES = (
    "rainwater_tanks",
    "rainwater_tank_tests",
    "pressure_washers",
    "pressure_washer_tests",
    "dehumidifiers",
    "dehumidifier_tests",
    "water_coolers",
    "water_cooler_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    tank = rainwater_tanks.add_rainwater_tank(store, ACTOR, code="TANK-1")
    rainwater_tanks.record_test(
        store,
        ACTOR,
        tank["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    washer = pressure_washers.add_pressure_washer(store, ACTOR, code="WASHER-1")
    pressure_washers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    unit = dehumidifiers.add_dehumidifier(store, ACTOR, code="DEHUM-1")
    dehumidifiers.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    cooler = water_coolers.add_water_cooler(store, ACTOR, code="COOLER-1")
    water_coolers.record_test(
        store,
        ACTOR,
        cooler["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v41_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND40_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND40_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = rainwater_tanks.rainwater_tank_report(target)
        assert report["rainwater_tanks"][0]["latest_outcome"] == "pass"
        assert pressure_washers.pressure_washer_report(target)["pressure_washers"][0]["status"] == (
            "in_use"
        )
    finally:
        target.close()


def test_v40_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 40
    for table in ROUND40_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v40.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert rainwater_tanks.rainwater_tank_report(target)["rainwater_tanks"] == []
        assert water_coolers.water_cooler_report(target)["water_coolers"] == []
    finally:
        target.close()
