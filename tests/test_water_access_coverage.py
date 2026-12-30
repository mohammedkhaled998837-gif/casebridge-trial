"""water access branch coverage: filters, due-soon windows and totals."""

from casebridge import access_equipment, dse, emergency_lighting, water_safety
from tests.conftest import ACTOR


def test_filters_and_due_soon_windows(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    cold = water_safety.add_outlet(
        store, ACTOR, code="WC-1", kind="cold_tap", last_flushed_on="2026-01-01"
    )
    water_safety.add_outlet(store, ACTOR, code="WT-1", kind="hot_tap")
    assert [o["code"] for o in water_safety.list_outlets(store, kind="cold_tap")] == ["WC-1"]
    assert len(water_safety.list_outlets(store, status="in_service")) == 2
    report = water_safety.water_report(store, as_of="2026-01-07", due_within_days=2)
    assert [e["code"] for e in report["due_soon"]] == ["WC-1"]
    assert [e["code"] for e in report["never_flushed"]] == ["WT-1"]
    assert cold["checks"] == 0

    light = emergency_lighting.add_light(
        store, ACTOR, code="EL-1", kind="strip", last_tested_on="2026-01-01"
    )
    assert (
        emergency_lighting.list_lights(store, test_interval_days=30, kind="strip")[0]["id"]
        == light["id"]
    )
    light_report = emergency_lighting.emergency_lighting_report(
        store, test_interval_days=30, as_of="2026-01-28", due_within_days=7
    )
    assert [e["code"] for e in light_report["due_soon"]] == ["EL-1"]
    assert light_report["never_tested"] == []

    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2025-02-01",
        review_interval_days=365,
    )
    dse.add_assessment(
        store,
        ACTOR,
        staff_id=supervisor,
        assessed_by_staff_id=attorney,
        assessed_on="2026-01-05",
        review_interval_days=365,
    )
    dse_report = dse.dse_report(store, as_of="2026-01-20", due_within_days=30)
    assert [e["staff_id"] for e in dse_report["review_due_soon"]] == [attorney]
    assert dse_report["totals"]["never_assessed"] == 0
    assert dse.list_actions(store, assessment_id=assessment["id"]) == []

    ladder = access_equipment.add_equipment(
        store, ACTOR, code="LAD-1", kind="platform", last_inspected_on="2026-01-01"
    )
    assert access_equipment.list_equipment(store, kind="platform")[0]["id"] == ladder["id"]
    access_report = access_equipment.access_report(store, as_of="2026-03-25", due_within_days=14)
    assert [e["code"] for e in access_report["due_soon"]] == ["LAD-1"]
    assert access_report["in_service_by_kind"] == {"platform": 1}
