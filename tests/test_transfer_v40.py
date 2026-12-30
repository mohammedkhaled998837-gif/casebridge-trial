"""Schema v40 export/import round trip and pre-v40 bundle import."""

from casebridge import hearing_loops, heat_pumps, mobility_scooters, transfer, water_softeners
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND39_TABLES = (
    "mobility_scooters",
    "mobility_scooter_tests",
    "hearing_loops",
    "hearing_loop_tests",
    "water_softeners",
    "water_softener_tests",
    "heat_pumps",
    "heat_pump_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    scooter = mobility_scooters.add_mobility_scooter(store, ACTOR, code="SCOOTER-1")
    mobility_scooters.record_test(
        store,
        ACTOR,
        scooter["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    loop = hearing_loops.add_hearing_loop(store, ACTOR, code="LOOP-1")
    hearing_loops.record_test(
        store,
        ACTOR,
        loop["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    softener = water_softeners.add_water_softener(store, ACTOR, code="SOFTENER-1")
    water_softeners.record_test(
        store,
        ACTOR,
        softener["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    pump = heat_pumps.add_heat_pump(store, ACTOR, code="HEATPUMP-1")
    heat_pumps.record_test(
        store,
        ACTOR,
        pump["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v40_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND39_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND39_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = mobility_scooters.mobility_scooter_report(target)
        assert report["mobility_scooters"][0]["latest_outcome"] == "pass"
        assert hearing_loops.hearing_loop_report(target)["hearing_loops"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v39_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 39
    for table in ROUND39_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v39.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert mobility_scooters.mobility_scooter_report(target)["mobility_scooters"] == []
        assert heat_pumps.heat_pump_report(target)["heat_pumps"] == []
    finally:
        target.close()
