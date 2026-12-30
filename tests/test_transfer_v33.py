"""Schema v33 export/import round trip and pre-v33 bundle import."""

from casebridge import access_platforms, dust_extractors, forklifts, pallet_racking, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND32_TABLES = (
    "forklifts",
    "forklift_tests",
    "pallet_racking",
    "racking_checks",
    "access_platforms",
    "platform_tests",
    "dust_extractors",
    "extractor_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    truck = forklifts.add_forklift(store, ACTOR, code="FL-1")
    forklifts.record_test(
        store,
        ACTOR,
        truck["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    bay = pallet_racking.add_bay(store, ACTOR, code="RK-1")
    pallet_racking.record_check(
        store,
        ACTOR,
        bay["id"],
        checked_by_staff_id=attorney,
        outcome="pass",
        checked_on="2026-01-06",
    )
    platform = access_platforms.add_platform(store, ACTOR, code="AP-1")
    access_platforms.record_test(
        store,
        ACTOR,
        platform["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    extractor = dust_extractors.add_extractor(store, ACTOR, code="DE-1")
    dust_extractors.record_test(
        store,
        ACTOR,
        extractor["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v33_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND32_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND32_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert forklifts.forklift_report(target)["forklifts"][0]["latest_outcome"] == "pass"
        assert pallet_racking.bay_report(target)["pallet_racking"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v32_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 32
    for table in ROUND32_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v32.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert forklifts.forklift_report(target)["forklifts"] == []
        assert dust_extractors.extractor_report(target)["dust_extractors"] == []
    finally:
        target.close()
