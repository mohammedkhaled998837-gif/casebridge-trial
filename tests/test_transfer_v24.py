"""Schema v24 export/import round trip and pre-v24 bundle import."""

from casebridge import access_equipment, dse, emergency_lighting, transfer, water_safety
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND23_TABLES = (
    "water_outlets",
    "water_checks",
    "emergency_lights",
    "emergency_light_tests",
    "dse_assessments",
    "dse_actions",
    "access_equipment",
    "access_inspections",
)


def _seed(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    outlet = water_safety.add_outlet(store, ACTOR, code="WT-1", kind="hot_tap")
    water_safety.record_check(
        store,
        ACTOR,
        outlet["id"],
        checked_by_staff_id=attorney,
        flushed_minutes=3,
        temperature_tenths=560,
        checked_on="2026-01-05",
        minimum_flush_minutes=2,
    )
    light = emergency_lighting.add_light(store, ACTOR, code="EL-1")
    emergency_lighting.record_test(
        store,
        ACTOR,
        light["id"],
        tested_by_staff_id=attorney,
        test_kind="duration",
        duration_minutes=190,
        tested_on="2026-01-05",
    )
    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2026-01-05",
        review_interval_days=365,
        outcome="actions_required",
    )
    dse.add_action(
        store,
        ACTOR,
        assessment["id"],
        title="Monitor riser",
        owner_staff_id=supervisor,
        due_on="2026-01-20",
    )
    ladder = access_equipment.add_equipment(store, ACTOR, code="LAD-1")
    access_equipment.record_inspection(
        store,
        ACTOR,
        ladder["id"],
        inspected_by_staff_id=attorney,
        outcome="pass",
        inspected_on="2026-01-05",
    )


def test_v24_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND23_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND23_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert water_safety.water_report(target, as_of="2026-01-06")["totals"]["in_service"] == 1
        assert (
            emergency_lighting.emergency_lighting_report(
                target, test_interval_days=30, as_of="2026-01-06"
            )["totals"]["in_service"]
            == 1
        )
        assert dse.dse_report(target, as_of="2026-01-06")["totals"]["open_actions"] == 1
        assert (
            access_equipment.access_report(target, as_of="2026-01-06")["totals"]["in_service"] == 1
        )
    finally:
        target.close()


def test_v23_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 23
    for table in ROUND23_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v23.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert water_safety.water_report(target)["totals"]["outlets"] == 0
        assert access_equipment.access_report(target)["totals"]["equipment"] == 0
    finally:
        target.close()
