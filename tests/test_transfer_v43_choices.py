"""Pre-v43 bundles and databases keep the choices rows were judged by."""

from casebridge import aircon_units, automatic_doors, defibrillators, transfer
from casebridge.store import Store
from tests.conftest import ACTOR


def test_v42_bundle_rows_keep_historical_choices(clinic, tmp_path):
    store = clinic["store"]
    aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=30)
    automatic_doors.add_door(store, ACTOR, code="DO-1", closing_force_ceiling_n=100)
    defibrillators.add_defibrillator(store, ACTOR, code="AED-1", check_interval_days=10)
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 44
    # Simulate a bundle written before the choices existed.
    bundle["schema_version"] = 42
    for table, column in (
        ("aircon_units", "cooling_drop_floor_c_x10"),
        ("automatic_doors", "closing_force_ceiling_n"),
        ("defibrillators", "check_interval_days"),
    ):
        for row in bundle["tables"][table]:
            del row[column]
    target = Store(tmp_path / "restored.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        # Historical values by hand: floor 50, ceiling 150, interval 30.
        assert aircon_units.list_aircon(target)[0]["cooling_drop_floor_c_x10"] == 50
        assert automatic_doors.list_doors(target)[0]["closing_force_ceiling_n"] == 150
        assert defibrillators.list_defibrillators(target)[0]["check_interval_days"] == 30
    finally:
        target.close()


def test_v42_database_upgrades_with_historical_choices(tmp_path):
    path = tmp_path / "clinic.db"
    store = Store(path)
    aircon_units.add_aircon(store, ACTOR, code="AC-1", cooling_drop_floor_c_x10=30)
    # Rewind to the pre-v43 shape: no choice columns, version 42.
    for table, column in (
        ("aircon_units", "cooling_drop_floor_c_x10"),
        ("automatic_doors", "closing_force_ceiling_n"),
        ("defibrillators", "check_interval_days"),
    ):
        store.conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    store.conn.execute("PRAGMA user_version = 42")
    store.close()
    upgraded = Store(path)
    try:
        assert upgraded.conn.execute("PRAGMA user_version").fetchone()[0] == 44
        # The existing unit keeps the value it was judged by: 50.
        assert aircon_units.list_aircon(upgraded)[0]["cooling_drop_floor_c_x10"] == 50
    finally:
        upgraded.close()
