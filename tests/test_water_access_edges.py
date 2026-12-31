"""water access edges: attention, metrics, CSV privacy and validation."""

import pytest
from conftest import CHOICES

from casebridge import (
    access_equipment,
    attention,
    csv_import,
    dse,
    emergency_lighting,
    observability,
    water_safety,
)
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _seed(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    outlet = water_safety.add_outlet(
        store, ACTOR, code="WT-9", kind="shower", location_detail="secret shower"
    )
    water_safety.record_check(
        store,
        ACTOR,
        outlet["id"],
        checked_by_staff_id=attorney,
        flushed_minutes=3,
        temperature_tenths=400,
        checked_on="2026-01-05",
        action_detail="booster fitted",
        minimum_flush_minutes=2,
    )
    light = emergency_lighting.add_light(
        store, ACTOR, code="EL-9", location_detail="secret corridor"
    )
    emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=attorney,
        duration_minutes=0,
        tested_on="2026-01-05",
        fault_detail="did not light",
    )
    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2026-01-05",
        review_interval_days=365,
        outcome="actions_required",
        health_detail="secret health",
    )
    dse.add_action(
        store,
        ACTOR,
        assessment["id"],
        title="Footrest",
        owner_staff_id=supervisor,
        due_on="2026-01-10",
    )
    ladder = access_equipment.add_equipment(
        store, ACTOR, code="LAD-9", location_detail="secret store"
    )
    access_equipment.record_inspection(
        store,
        ACTOR,
        ladder["id"],
        inspected_by_staff_id=attorney,
        outcome="fail",
        inspected_on="2026-01-05",
        defect_detail="bent stile",
    )
    return store


def test_attention_and_health_surface_water_access(clinic, uk_limits):
    store = _seed(clinic)
    from datetime import date

    items = attention.attention_report(store, as_of=date(2026, 2, 1), choices=CHOICES)
    areas = {item["area"] for item in items["items"]}
    assert {"water", "emergency_lighting", "dse", "access"} <= areas
    health = observability.health(store)
    assert health["schema_version"] == 51
    assert health["water_out_of_service"] == 1
    assert health["emergency_lights_out_of_service"] == 1
    assert health["dse_overdue_actions"] == 1
    assert health["access_quarantined"] == 1
    metrics = observability.metrics_text(store)
    assert "casebridge_water_out_of_service 1" in metrics
    assert "casebridge_access_quarantined 1" in metrics


def test_csv_exports_exclude_private_detail(clinic, tmp_path):
    store = _seed(clinic)
    for table in (
        "water_outlets",
        "water_checks",
        "emergency_lights",
        "emergency_light_tests",
        "dse_assessments",
        "dse_actions",
        "access_equipment",
        "access_inspections",
    ):
        path = tmp_path / f"{table}.csv"
        csv_import.write_csv_export(store, table, path)
        text = path.read_text(encoding="utf-8")
        assert "secret" not in text, table
        assert "location_detail" not in text, table
        assert "health_detail" not in text, table


def test_validation_edges(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError):
        water_safety.add_outlet(store, ACTOR, code="X-1", flush_interval_days=0)
    with pytest.raises(ValidationError):
        emergency_lighting.add_light(store, ACTOR, code="X-2", rated_duration_minutes=0)
    with pytest.raises(ValidationError):
        access_equipment.add_equipment(store, ACTOR, code="X-3", kind="crane")
    outlet = water_safety.add_outlet(store, ACTOR, code="WT-2", kind="other")
    check = water_safety.record_check(
        store,
        ACTOR,
        outlet["id"],
        checked_by_staff_id=staff,
        flushed_minutes=2,
        temperature_tenths=999,
        checked_on="2026-01-05",
        minimum_flush_minutes=2,
    )
    assert check["verdict"] == "pass"  # other kinds have no temperature band
    report = water_safety.water_report(store, as_of="2026-01-06", due_within_days=7)
    assert report["due_soon"][0]["code"] == "WT-2"
