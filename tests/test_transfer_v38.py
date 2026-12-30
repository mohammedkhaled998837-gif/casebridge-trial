"""Schema v38 export/import round trip and pre-v38 bundle import."""

from casebridge import (
    car_park_barriers,
    commercial_dishwashers,
    fire_doors,
    laundry_dryers,
    transfer,
)
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND37_TABLES = (
    "fire_doors",
    "fire_door_tests",
    "car_park_barriers",
    "car_park_barrier_tests",
    "commercial_dishwashers",
    "commercial_dishwasher_tests",
    "laundry_dryers",
    "laundry_dryer_tests",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    door = fire_doors.add_fire_door(store, ACTOR, code="FDOOR-1")
    fire_doors.record_test(
        store,
        ACTOR,
        door["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    barrier = car_park_barriers.add_car_park_barrier(store, ACTOR, code="BAR-1")
    car_park_barriers.record_test(
        store,
        ACTOR,
        barrier["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
    )
    washer = commercial_dishwashers.add_commercial_dishwasher(store, ACTOR, code="DISH-1")
    commercial_dishwashers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-07",
    )
    dryer = laundry_dryers.add_laundry_dryer(store, ACTOR, code="DRY-1")
    laundry_dryers.record_test(
        store,
        ACTOR,
        dryer["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-08",
    )


def test_v38_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND37_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND37_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        report = fire_doors.fire_door_report(target)
        assert report["fire_doors"][0]["latest_outcome"] == "pass"
        assert (
            car_park_barriers.car_park_barrier_report(target)["car_park_barriers"][0]["status"]
            == "in_use"
        )
    finally:
        target.close()


def test_v37_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 37
    for table in ROUND37_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v37.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert fire_doors.fire_door_report(target)["fire_doors"] == []
        assert laundry_dryers.laundry_dryer_report(target)["laundry_dryers"] == []
    finally:
        target.close()
