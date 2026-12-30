"""Schema v34 export/import round trip and pre-v34 bundle import."""

from casebridge import conveyor_belts, overhead_cranes, roller_shutters, transfer, waste_compactors
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND33_TABLES = (
    "overhead_cranes",
    "crane_tests",
    "conveyor_belts",
    "conveyor_tests",
    "roller_shutters",
    "shutter_tests",
    "waste_compactors",
    "compactor_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    crane = overhead_cranes.add_crane(store, ACTOR, code="OC-1")
    overhead_cranes.record_test(
        store,
        ACTOR,
        crane["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    belt = conveyor_belts.add_conveyor(store, ACTOR, code="CB-1")
    conveyor_belts.record_test(
        store,
        ACTOR,
        belt["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    shutter = roller_shutters.add_shutter(store, ACTOR, code="RS-1")
    roller_shutters.record_test(
        store,
        ACTOR,
        shutter["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    compactor = waste_compactors.add_compactor(store, ACTOR, code="WC-1")
    waste_compactors.record_test(
        store,
        ACTOR,
        compactor["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v34_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND33_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND33_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            overhead_cranes.crane_report(target)["overhead_cranes"][0]["latest_outcome"] == "pass"
        )
        assert conveyor_belts.conveyor_report(target)["conveyor_belts"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v33_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 33
    for table in ROUND33_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v33.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert overhead_cranes.crane_report(target)["overhead_cranes"] == []
        assert waste_compactors.compactor_report(target)["waste_compactors"] == []
    finally:
        target.close()
