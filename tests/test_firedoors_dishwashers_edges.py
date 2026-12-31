"""firedoors dishwashers edges: fire doors, car park barriers, dishwashers, dryers."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    car_park_barriers,
    commercial_dishwashers,
    csv_exports,
    fire_doors,
    laundry_dryers,
    observability,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_fire_door_gap_and_reported_signage(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    door = fire_doors.add_fire_door(store, ACTOR, code="FDOOR-1", door_width_mm=1000)
    assert door["test_overdue"] is True
    with pytest.raises(RuleError):
        fire_doors.add_fire_door(store, ACTOR, code="FDOOR-1")
    result = fire_doors.record_test(
        store,
        ACTOR,
        door["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        signage_ok=False,
    )
    assert result["status"] == "in_use" and result["signage_faulty"] is True
    result = fire_doors.record_test(
        store,
        ACTOR,
        door["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        gap_mm=9,
    )
    assert result["status"] == "out_of_service" and result["gap_excessive"] is True
    with pytest.raises(ValidationError):
        fire_doors.record_test(
            store,
            ACTOR,
            door["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            damaged_seals=3,
        )
    result = fire_doors.record_test(
        store, ACTOR, door["id"], tested_by_staff_id=staff, outcome="pass", tested_on="2026-01-07"
    )
    assert result["status"] == "in_use"
    report = fire_doors.fire_door_report(store, as_of="2026-01-08")
    assert report["available_door_width_mm"] == 1000
    assert len(fire_doors.list_tests(store, fire_door_id=door["id"])) == 3


def test_barrier_force_and_beacon(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    barrier = car_park_barriers.add_car_park_barrier(
        store, ACTOR, code="BAR-1", boom_length_mm=5000
    )
    result = car_park_barriers.record_test(
        store,
        ACTOR,
        barrier["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        beacon_ok=False,
    )
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    result = car_park_barriers.record_test(
        store,
        ACTOR,
        barrier["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        closing_force_n=400,
    )
    assert result["status"] == "out_of_service"
    assert result["closing_force_excessive"] is True
    report = car_park_barriers.car_park_barrier_report(store, as_of="2026-01-07")
    assert report["available_boom_length_mm"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        car_park_barriers.record_test(
            store,
            ACTOR,
            barrier["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_dishwasher_temperature_and_display(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    washer = commercial_dishwashers.add_commercial_dishwasher(
        store, ACTOR, code="DISH-1", racks_per_hour=40
    )
    result = commercial_dishwashers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    report = commercial_dishwashers.commercial_dishwasher_report(store, as_of="2026-01-06")
    assert report["available_racks_per_hour"] == 40
    result = commercial_dishwashers.record_test(
        store,
        ACTOR,
        washer["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        heater_ok=False,
        defects_detail="heater element open circuit",
    )
    assert result["status"] == "out_of_service" and result["heater_failed"] is True
    commercial_dishwashers.decommission_commercial_dishwasher(
        store, ACTOR, washer["id"], note="retired"
    )
    with pytest.raises(StateError):
        commercial_dishwashers.record_test(
            store,
            ACTOR,
            washer["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_dryer_exhaust_and_lint(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    dryer = laundry_dryers.add_laundry_dryer(store, ACTOR, code="DRY-1")
    result = laundry_dryers.record_test(
        store,
        ACTOR,
        dryer["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        display_ok=False,
    )
    assert result["status"] == "in_use" and result["display_faulty"] is True
    result = laundry_dryers.record_test(
        store,
        ACTOR,
        dryer["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        lint_blockage_pct=60,
    )
    assert result["status"] == "out_of_service"
    assert result["lint_blockage_excessive"] is True
    report = laundry_dryers.laundry_dryer_report(store, as_of="2026-01-07")
    assert report["available_capacity_kg"] == 0


def test_firedoors_dishwashers_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    door = fire_doors.add_fire_door(
        store, ACTOR, code="FDOOR-9", location_detail="secret stairwell", last_test_on="2025-01-01"
    )
    fire_doors.record_test(
        store,
        ACTOR,
        door["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        closer_ok=False,
        defects_detail="closer arm detached",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "fire_doors" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["fire_doors_out_of_service"] == 1
    assert health["fire_door_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["fire_doors"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret stairwell" not in str([tuple(r) for r in rows])
