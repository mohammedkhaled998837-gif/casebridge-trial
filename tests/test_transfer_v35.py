"""Schema v35 export/import round trip and pre-v35 bundle import."""

from casebridge import cold_rooms, escalators, pressure_vessels, transfer, vehicle_lifts
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND34_TABLES = (
    "escalators",
    "escalator_tests",
    "pressure_vessels",
    "vessel_tests",
    "cold_rooms",
    "cold_room_tests",
    "vehicle_lifts",
    "vehicle_lift_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    escalator = escalators.add_escalator(store, ACTOR, code="ESC-1")
    escalators.record_test(
        store,
        ACTOR,
        escalator["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    vessel = pressure_vessels.add_vessel(store, ACTOR, code="PV-1")
    pressure_vessels.record_test(
        store,
        ACTOR,
        vessel["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    room = cold_rooms.add_cold_room(store, ACTOR, code="CR-1")
    cold_rooms.record_test(
        store,
        ACTOR,
        room["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    lift = vehicle_lifts.add_vehicle_lift(store, ACTOR, code="VL-1")
    vehicle_lifts.record_test(
        store,
        ACTOR,
        lift["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v35_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND34_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND34_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert escalators.escalator_report(target)["escalators"][0]["latest_outcome"] == "pass"
        assert pressure_vessels.vessel_report(target)["pressure_vessels"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v34_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 34
    for table in ROUND34_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v34.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert escalators.escalator_report(target)["escalators"] == []
        assert vehicle_lifts.vehicle_lift_report(target)["vehicle_lifts"] == []
    finally:
        target.close()
