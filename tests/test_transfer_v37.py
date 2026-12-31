"""Schema v37 export/import round trip and pre-v37 bundle import."""

from casebridge import extraction_hoods, fire_extinguishers, tail_lifts, transfer, water_heaters
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND36_TABLES = (
    "fire_extinguishers",
    "extinguisher_tests",
    "water_heaters",
    "water_heater_tests",
    "tail_lifts",
    "tail_lift_tests",
    "extraction_hoods",
    "extraction_hood_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    extinguisher = fire_extinguishers.add_extinguisher(store, ACTOR, code="EXT-1")
    fire_extinguishers.record_test(
        store,
        ACTOR,
        extinguisher["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    plant = water_heaters.add_water_heater(store, ACTOR, code="HEAT-1")
    water_heaters.record_test(
        store,
        ACTOR,
        plant["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    tower = tail_lifts.add_tail_lift(store, ACTOR, code="TAIL-1")
    tail_lifts.record_test(
        store,
        ACTOR,
        tower["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    hood = extraction_hoods.add_extraction_hood(store, ACTOR, code="HOOD-1")
    extraction_hoods.record_test(
        store,
        ACTOR,
        hood["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v37_round_trip(clinic, tmp_path, uk_limits):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND36_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND36_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = fire_extinguishers.extinguisher_report(target)
        assert report["fire_extinguishers"][0]["latest_outcome"] == "pass"
        assert water_heaters.water_heater_report(target)["water_heaters"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v36_bundle_still_imports(clinic, tmp_path, uk_limits):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 36
    for table in ROUND36_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v36.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert fire_extinguishers.extinguisher_report(target)["fire_extinguishers"] == []
        assert extraction_hoods.extraction_hood_report(target)["extraction_hoods"] == []
    finally:
        target.close()
