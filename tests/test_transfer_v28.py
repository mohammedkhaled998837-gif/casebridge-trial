"""Schema v28 export/import round trip and pre-v28 bundle import."""

from casebridge import cctv_cameras, ev_chargers, generators, solar_arrays, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND27_TABLES = (
    "generators",
    "generator_tests",
    "ev_chargers",
    "ev_charger_inspections",
    "cctv_cameras",
    "cctv_checks",
    "solar_arrays",
    "solar_readings",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    gen = generators.add_generator(store, ACTOR, code="GEN-1")
    generators.record_test(
        store, ACTOR, gen["id"], tested_by_staff_id=attorney, outcome="pass", tested_on="2026-01-05"
    )
    charger = ev_chargers.add_charger(store, ACTOR, code="EV-1")
    ev_chargers.record_inspection(
        store,
        ACTOR,
        charger["id"],
        inspected_by_staff_id=attorney,
        outcome="pass",
        inspected_on="2026-01-06",
    )
    camera = cctv_cameras.add_camera(store, ACTOR, code="CAM-1")
    cctv_cameras.record_check(
        store,
        ACTOR,
        camera["id"],
        checked_by_staff_id=attorney,
        checked_on="2026-01-07",
        retention_days_observed=35,
    )
    array = solar_arrays.add_array(
        store, ACTOR, code="PV-1", fault_ratio_pct=50, underperforming_ratio_pct=80
    )
    solar_arrays.record_reading(
        store,
        ACTOR,
        array["id"],
        recorded_by_staff_id=attorney,
        generation_kwh_x10=950,
        expected_kwh_x10=1000,
        recorded_on="2026-01-08",
    )


def test_v28_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND27_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND27_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert generators.generator_report(target)["generators"][0]["latest_outcome"] == "pass"
        assert solar_arrays.array_report(target)["arrays"][0]["latest_verdict"] == "ok"
    finally:
        target.close()


def test_v27_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 27
    for table in ROUND27_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v27.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert generators.generator_report(target)["generators"] == []
        assert solar_arrays.array_report(target)["arrays"] == []
    finally:
        target.close()
