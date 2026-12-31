"""Schema v26 export/import round trip and pre-v26 bundle import."""

from casebridge import air_quality, continuity, gritting, pest_control, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND25_TABLES = (
    "pest_contracts",
    "pest_visits",
    "salt_stores",
    "gritting_runs",
    "air_monitors",
    "air_readings",
    "continuity_exercises",
    "continuity_actions",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    contract = pest_control.add_contract(store, ACTOR, code="PEST-1")
    pest_control.record_visit(
        store,
        ACTOR,
        contract["id"],
        visited_by_staff_id=attorney,
        activity_found="low",
        visited_on="2026-01-05",
    )
    salt = gritting.add_store(store, ACTOR, code="SALT-1", stock_kg=200)
    gritting.record_run(
        store,
        ACTOR,
        salt["id"],
        run_by_staff_id=attorney,
        salt_used_kg=40,
        gritting_threshold_c_x10=30,
        run_on="2026-01-06",
    )
    monitor = air_quality.add_monitor(store, ACTOR, code="AIR-1")
    air_quality.record_reading(
        store,
        ACTOR,
        monitor["id"],
        recorded_by_staff_id=attorney,
        co2_ppm=700,
        recorded_on="2026-01-07",
    )
    exercise = continuity.record_exercise(
        store, ACTOR, reference="BC-1", led_by_staff_id=attorney, exercised_on="2026-01-08"
    )
    continuity.add_action(
        store,
        ACTOR,
        exercise["id"],
        owner_staff_id=attorney,
        action_detail="test generator",
        due_on="2026-02-01",
    )


def test_v26_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND25_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND25_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert gritting.gritting_report(target)["total_stock_kg"] == 160
        assert len(continuity.continuity_report(target)["open_actions"]) == 1
    finally:
        target.close()


def test_v25_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 25
    for table in ROUND25_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v25.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert pest_control.pest_report(target)["contracts"] == []
        assert continuity.continuity_report(target)["exercises"] == []
    finally:
        target.close()
