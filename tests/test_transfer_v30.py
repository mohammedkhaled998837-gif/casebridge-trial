"""Schema v30 export/import round trip and pre-v30 bundle import."""

from casebridge import (
    air_compressors,
    emergency_showers,
    fuel_tanks,
    lightning_protection,
    transfer,
)
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND29_TABLES = (
    "lightning_systems",
    "lightning_inspections",
    "air_compressors",
    "compressor_examinations",
    "fuel_tanks",
    "fuel_tank_inspections",
    "emergency_showers",
    "emergency_shower_checks",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    system = lightning_protection.add_system(store, ACTOR, code="LPS-1")
    lightning_protection.record_inspection(
        store,
        ACTOR,
        system["id"],
        inspected_by_staff_id=attorney,
        outcome="pass",
        inspected_on="2026-01-05",
    )
    unit = air_compressors.add_compressor(store, ACTOR, code="CMP-1")
    air_compressors.record_examination(
        store,
        ACTOR,
        unit["id"],
        examined_by_staff_id=attorney,
        outcome="pass",
        examined_on="2026-01-06",
    )
    tank = fuel_tanks.add_tank(store, ACTOR, code="TANK-1")
    fuel_tanks.record_inspection(
        store,
        ACTOR,
        tank["id"],
        inspected_by_staff_id=attorney,
        outcome="pass",
        inspected_on="2026-01-07",
    )
    shower = emergency_showers.add_shower(store, ACTOR, code="SHW-1")
    emergency_showers.record_check(
        store,
        ACTOR,
        shower["id"],
        checked_by_staff_id=attorney,
        outcome="pass",
        checked_on="2026-01-08",
    )


def test_v30_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND29_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND29_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            lightning_protection.lightning_report(target)["lightning_systems"][0]["latest_outcome"]
            == "pass"
        )
        assert fuel_tanks.fuel_tank_report(target)["fuel_tanks"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v29_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 29
    for table in ROUND29_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v29.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert lightning_protection.lightning_report(target)["lightning_systems"] == []
        assert emergency_showers.shower_report(target)["emergency_showers"] == []
    finally:
        target.close()
