"""cranes compactors edges: overhead cranes, conveyor belts, roller shutters, compactors."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    conveyor_belts,
    csv_exports,
    observability,
    overhead_cranes,
    roller_shutters,
    waste_compactors,
)
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_crane_isolation_and_reported_horn(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    crane = overhead_cranes.add_crane(store, ACTOR, code="OC-1", rated_capacity_kg=4000)
    assert crane["test_overdue"] is True
    with pytest.raises(RuleError):
        overhead_cranes.add_crane(store, ACTOR, code="OC-1")
    result = overhead_cranes.record_test(
        store,
        ACTOR,
        crane["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        load_test_kg=4000,
        horn_ok=False,
    )
    assert result["status"] == "in_use" and result["horn_faulty"] is True
    result = overhead_cranes.record_test(
        store,
        ACTOR,
        crane["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        load_test_kg=4000,
        rope_wear_pct=15,
    )
    assert result["status"] == "out_of_service" and result["rope_worn"] is True
    with pytest.raises(ValidationError):
        overhead_cranes.record_test(
            store,
            ACTOR,
            crane["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
            load_test_kg=1000,
        )
    result = overhead_cranes.record_test(
        store,
        ACTOR,
        crane["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-07",
        load_test_kg=4000,
    )
    assert result["status"] == "in_use"
    report = overhead_cranes.crane_report(store, as_of="2026-01-08")
    assert report["available_capacity_kg"] == 4000
    assert len(overhead_cranes.list_tests(store, crane_id=crane["id"])) == 3


def test_conveyor_throughput_and_tracking(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    belt = conveyor_belts.add_conveyor(store, ACTOR, code="CB-1", rated_throughput_kg_h=1500)
    result = conveyor_belts.record_test(
        store,
        ACTOR,
        belt["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        throughput_kg_h=1500,
        tracking_ok=False,
    )
    assert result["status"] == "in_use" and result["tracking_faulty"] is True
    result = conveyor_belts.record_test(
        store,
        ACTOR,
        belt["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        throughput_kg_h=900,
    )
    assert result["status"] == "out_of_service" and result["throughput_short"] is True
    report = conveyor_belts.conveyor_report(store, as_of="2026-01-07")
    assert report["available_throughput_kg_h"] == 0
    assert len(report["out_of_service"]) == 1
    with pytest.raises(ValidationError):
        conveyor_belts.record_test(
            store,
            ACTOR,
            belt["id"],
            tested_by_staff_id=staff,
            outcome="fail",
            tested_on="2026-01-07",
        )


def test_roller_shutter_force_and_photocell(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    shutter = roller_shutters.add_shutter(
        store, ACTOR, code="RS-1", opening_width_cm=400, opening_height_cm=250
    )
    result = roller_shutters.record_test(
        store,
        ACTOR,
        shutter["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        photocell_ok=False,
    )
    assert result["status"] == "in_use" and result["photocell_faulty"] is True
    report = roller_shutters.shutter_report(store, as_of="2026-01-06")
    assert report["available_opening_cm2"] == 100000
    result = roller_shutters.record_test(
        store,
        ACTOR,
        shutter["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-06",
        safety_edge_ok=False,
        defects_detail="safety edge dead",
    )
    assert result["status"] == "out_of_service" and result["safety_edge_failed"] is True
    roller_shutters.decommission_shutter(store, ACTOR, shutter["id"], note="retired")
    with pytest.raises(StateError):
        roller_shutters.record_test(
            store,
            ACTOR,
            shutter["id"],
            tested_by_staff_id=staff,
            outcome="pass",
            tested_on="2026-01-07",
        )


def test_waste_compactor_pressure_and_beacon(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    compactor = waste_compactors.add_compactor(store, ACTOR, code="WC-1")
    result = waste_compactors.record_test(
        store,
        ACTOR,
        compactor["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-05",
        beacon_ok=False,
    )
    assert result["status"] == "in_use" and result["beacon_faulty"] is True
    result = waste_compactors.record_test(
        store,
        ACTOR,
        compactor["id"],
        tested_by_staff_id=staff,
        outcome="advisory",
        tested_on="2026-01-06",
        hydraulic_pressure_bar=260,
    )
    assert result["status"] == "out_of_service" and result["pressure_excessive"] is True
    report = waste_compactors.compactor_report(store, as_of="2026-01-07")
    assert report["available_capacity_kg"] == 0


def test_cranes_compactors_attention_health_and_csv_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    crane = overhead_cranes.add_crane(
        store, ACTOR, code="OC-9", location_detail="secret bay", last_test_on="2025-01-01"
    )
    overhead_cranes.record_test(
        store,
        ACTOR,
        crane["id"],
        tested_by_staff_id=staff,
        outcome="fail",
        tested_on="2026-01-05",
        brake_ok=False,
        defects_detail="brake slips",
    )
    items = attention.attention_report(store, as_of="2026-01-06", choices=CHOICES)["items"]
    assert any(i["area"] == "overhead_cranes" and i["severity"] == "high" for i in items)
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["overhead_cranes_out_of_service"] == 1
    assert health["crane_tests"] == 1
    columns, query = csv_exports.EXPORT_QUERIES["overhead_cranes"]
    assert "location_detail" not in columns
    rows = store.conn.execute(query).fetchall()
    assert "secret bay" not in str([tuple(r) for r in rows])
