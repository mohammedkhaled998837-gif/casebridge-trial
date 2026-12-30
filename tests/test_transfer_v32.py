"""Schema v32 export/import round trip and pre-v32 bundle import."""

from casebridge import autoclaves, dock_levellers, fume_cupboards, hoists, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND31_TABLES = (
    "fume_cupboards",
    "fume_cupboard_tests",
    "autoclaves",
    "autoclave_tests",
    "hoists",
    "hoist_tests",
    "dock_levellers",
    "dock_leveller_checks",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    cupboard = fume_cupboards.add_cupboard(store, ACTOR, code="FC-1")
    fume_cupboards.record_test(
        store,
        ACTOR,
        cupboard["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    autoclave = autoclaves.add_autoclave(store, ACTOR, code="AC-1")
    autoclaves.record_test(
        store,
        ACTOR,
        autoclave["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    hoist = hoists.add_hoist(store, ACTOR, code="H-1")
    hoists.record_test(
        store,
        ACTOR,
        hoist["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    leveller = dock_levellers.add_leveller(store, ACTOR, code="DL-1")
    dock_levellers.record_check(
        store,
        ACTOR,
        leveller["id"],
        checked_by_staff_id=attorney,
        outcome="pass",
        checked_on="2026-01-08",
    )


def test_v32_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND31_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND31_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            fume_cupboards.cupboard_report(target)["fume_cupboards"][0]["latest_outcome"] == "pass"
        )
        assert dock_levellers.leveller_report(target)["dock_levellers"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v31_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 31
    for table in ROUND31_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v31.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert fume_cupboards.cupboard_report(target)["fume_cupboards"] == []
        assert hoists.hoist_report(target)["hoists"] == []
    finally:
        target.close()
