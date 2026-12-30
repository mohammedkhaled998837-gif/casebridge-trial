"""Schema v29 export/import round trip and pre-v29 bundle import."""

from casebridge import aircon_units, automatic_doors, intruder_alarms, transfer, ups_units
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND28_TABLES = (
    "ups_units",
    "ups_tests",
    "intruder_alarms",
    "intruder_alarm_tests",
    "aircon_units",
    "aircon_services",
    "automatic_doors",
    "automatic_door_checks",
)


def _seed(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    unit = ups_units.add_ups(store, ACTOR, code="UPS-1", battery_health_floor_pct=70)
    ups_units.record_test(
        store,
        ACTOR,
        unit["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-05",
    )
    alarm = intruder_alarms.add_alarm(store, ACTOR, code="ALM-1")
    intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=attorney,
        outcome="pass",
        tested_on="2026-01-06",
        zones_tested=8,
    )
    ac = aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=50)
    aircon_units.record_service(
        store,
        ACTOR,
        ac["id"],
        serviced_by_staff_id=attorney,
        outcome="pass",
        serviced_on="2026-01-07",
    )
    door = automatic_doors.add_door(store, ACTOR, code="DOOR-1", closing_force_ceiling_n=150)
    automatic_doors.record_check(
        store,
        ACTOR,
        door["id"],
        checked_by_staff_id=attorney,
        outcome="pass",
        checked_on="2026-01-08",
    )


def test_v29_round_trip(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 46
    for table in ROUND28_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND28_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert ups_units.ups_report(target)["ups_units"][0]["latest_outcome"] == "pass"
        assert aircon_units.aircon_report(target)["aircon_units"][0]["status"] == "in_use"
    finally:
        target.close()


def test_v28_bundle_still_imports(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 28
    for table in ROUND28_TABLES:
        bundle["tables"].pop(table, None)
    target = Store(tmp_path / "restored-v28.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        assert ups_units.ups_report(target)["ups_units"] == []
        assert automatic_doors.door_report(target)["automatic_doors"] == []
    finally:
        target.close()
