"""Schema v27 export/import round trip and pre-v27 bundle import."""

from casebridge import defibrillators, heating, kitchen_fridges, lifts, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND26_TABLES = (
    "lifts",
    "lift_services",
    "boilers",
    "heating_checks",
    "fridges",
    "fridge_logs",
    "defibrillators",
    "defibrillator_checks",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    lift = lifts.add_lift(store, ACTOR, code="LIFT-1")
    lifts.record_service(
        store,
        ACTOR,
        lift["id"],
        serviced_by_staff_id=attorney,
        outcome="pass",
        serviced_on="2026-01-05",
    )
    boiler = heating.add_boiler(store, ACTOR, code="BOILER-1")
    heating.record_check(
        store,
        ACTOR,
        boiler["id"],
        checked_by_staff_id=attorney,
        flow_temp_c=70,
        pressure_bar_x10=15,
        checked_on="2026-01-06",
    )
    fridge = kitchen_fridges.add_fridge(store, ACTOR, code="FRIDGE-1", target_max_c_x10=50)
    kitchen_fridges.record_log(
        store,
        ACTOR,
        fridge["id"],
        recorded_by_staff_id=attorney,
        temp_c_x10=40,
        recorded_on="2026-01-07",
    )
    unit = defibrillators.add_defibrillator(
        store,
        ACTOR,
        code="AED-1",
        check_interval_days=30,
        pads_expire_on="2027-06-01",
        battery_expire_on="2028-01-01",
    )
    defibrillators.record_check(
        store,
        ACTOR,
        unit["id"],
        checked_by_staff_id=attorney,
        self_test="pass",
        checked_on="2026-01-08",
    )


def test_v27_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 50
    for table in ROUND26_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND26_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert lifts.lift_report(target)["lifts"][0]["latest_outcome"] == "pass"
        assert heating.heating_report(target)["boilers"][0]["latest_verdict"] == "safe"
    finally:
        target.close()


def test_v26_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 26
    for table in ROUND26_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v26.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert lifts.lift_report(target)["lifts"] == []
        assert defibrillators.defibrillator_report(target)["defibrillators"] == []
    finally:
        target.close()
