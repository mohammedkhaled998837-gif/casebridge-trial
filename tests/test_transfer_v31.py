"""Schema v31 export/import round trip and pre-v31 bundle import."""

from casebridge import fire_dampers, gas_detectors, sewage_pumps, smoke_vents, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND30_TABLES = (
    "gas_detectors",
    "gas_detector_calibrations",
    "fire_dampers",
    "fire_damper_tests",
    "smoke_vents",
    "smoke_vent_tests",
    "sewage_pumps",
    "sewage_pump_checks",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    detector = gas_detectors.add_detector(store, ACTOR, code="GAS-1")
    gas_detectors.record_calibration(
        store,
        ACTOR,
        detector["id"],
        calibrated_by_staff_id=attorney,
        outcome="pass",
        calibrated_on="2026-01-05",
    )
    damper = fire_dampers.add_damper(store, ACTOR, code="FD-1")
    fire_dampers.record_test(
        store,
        ACTOR,
        damper["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    vent = smoke_vents.add_vent(store, ACTOR, code="AOV-1")
    smoke_vents.record_test(
        store,
        ACTOR,
        vent["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    station = sewage_pumps.add_station(store, ACTOR, code="SP-1")
    sewage_pumps.record_check(
        store,
        ACTOR,
        station["id"],
        checked_by_staff_id=attorney,
        outcome="pass",
        checked_on="2026-01-08",
    )


def test_v31_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 44
    for table in ROUND30_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND30_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert (
            gas_detectors.gas_detector_report(target)["gas_detectors"][0]["latest_outcome"]
            == "pass"
        )
        assert sewage_pumps.station_report(target)["sewage_pumps"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v30_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 30
    for table in ROUND30_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v30.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert gas_detectors.gas_detector_report(target)["gas_detectors"] == []
        assert smoke_vents.vent_report(target)["smoke_vents"] == []
    finally:
        target.close()
