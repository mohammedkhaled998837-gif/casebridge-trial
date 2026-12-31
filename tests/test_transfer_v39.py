"""Schema v39 export/import round trip and pre-v39 bundle import."""

from casebridge import commercial_ovens, ice_machines, stairlifts, transfer, window_cradles
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND38_TABLES = (
    "commercial_ovens",
    "commercial_oven_tests",
    "ice_machines",
    "ice_machine_tests",
    "stairlifts",
    "stairlift_tests",
    "window_cradles",
    "window_cradle_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    oven = commercial_ovens.add_commercial_oven(store, ACTOR, code="OVEN-1")
    commercial_ovens.record_test(
        store,
        ACTOR,
        oven["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    machine = ice_machines.add_ice_machine(store, ACTOR, code="ICE-1")
    ice_machines.record_test(
        store,
        ACTOR,
        machine["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    lift = stairlifts.add_stairlift(store, ACTOR, code="STAIR-1")
    stairlifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    cradle = window_cradles.add_window_cradle(store, ACTOR, code="CRADLE-1")
    window_cradles.record_test(
        store,
        ACTOR,
        cradle["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v39_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND38_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND38_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = commercial_ovens.commercial_oven_report(target)
        assert report["commercial_ovens"][0]["latest_outcome"] == "pass"
        assert ice_machines.ice_machine_report(target)["ice_machines"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v38_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 38
    for table in ROUND38_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v38.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert commercial_ovens.commercial_oven_report(target)["commercial_ovens"] == []
        assert window_cradles.window_cradle_report(target)["window_cradles"] == []
    finally:
        target.close()
