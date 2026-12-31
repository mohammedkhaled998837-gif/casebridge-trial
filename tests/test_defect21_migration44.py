"""Defect 21: v42 bundles with solar/UPS rows and early-v43 databases.

The v43 clinic-choice columns reached solar_arrays and ups_units in a
merge after the transfer code learned the other three registers, so a
genuine v42 bundle carrying a solar array or a UPS unit was refused as
missing fields. Separately, v43 itself grew after some databases were
already marked 43, leaving them short of columns the current code
reads. Migration 44 re-asserts every v43 column so both shapes heal.
"""

from casebridge import defibrillators, solar_arrays, transfer, ups_units
from casebridge.store import Store
from tests.conftest import ACTOR


def test_v42_bundle_with_solar_and_ups_rows_imports(clinic, tmp_path):
    store = clinic["store"]
    solar_arrays.add_array(
        store, ACTOR, code="PV-1", fault_ratio_pct=70, underperforming_ratio_pct=90
    )
    ups_units.add_ups(store, ACTOR, code="UP-1", battery_health_floor_pct=60)
    bundle = transfer.export_bundle(store)
    # Simulate a bundle written before the choices existed: no choice
    # columns on the rows and no applied_import_files table at all.
    bundle["schema_version"] = 42
    del bundle["tables"]["applied_import_files"]
    for table, columns in (
        ("solar_arrays", ("fault_ratio_pct", "underperforming_ratio_pct")),
        ("ups_units", ("battery_health_floor_pct",)),
    ):
        for row in bundle["tables"][table]:
            for column in columns:
                del row[column]
    target = Store(tmp_path / "restored.db")
    try:
        transfer.import_bundle(target, ACTOR, bundle)
        # Historical values by hand: fault 50, underperforming 80,
        # battery floor 70 -- the values those rows were judged by.
        array = solar_arrays.list_arrays(target)[0]
        assert array["code"] == "PV-1"
        assert array["fault_ratio_pct"] == 50
        assert array["underperforming_ratio_pct"] == 80
        unit = ups_units.list_ups(target)[0]
        assert unit["code"] == "UP-1"
        assert unit["battery_health_floor_pct"] == 70
    finally:
        target.close()


def test_early_v43_database_missing_columns_heals_on_open(tmp_path):
    path = tmp_path / "clinic.db"
    store = Store(path)
    solar_arrays.add_array(
        store, ACTOR, code="PV-1", fault_ratio_pct=70, underperforming_ratio_pct=90
    )
    ups_units.add_ups(store, ACTOR, code="UP-1", battery_health_floor_pct=60)
    defibrillators.add_defibrillator(store, ACTOR, code="AED-1", check_interval_days=10)
    # Rewind to an early-v43 shape: marked 43 before every v43 column
    # existed, so some choice columns never landed.
    for table, column in (
        ("solar_arrays", "fault_ratio_pct"),
        ("solar_arrays", "underperforming_ratio_pct"),
        ("ups_units", "battery_health_floor_pct"),
        ("defibrillators", "check_interval_days"),
    ):
        store.conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    store.conn.execute("PRAGMA user_version = 43")
    store.close()
    healed = Store(path)
    try:
        assert healed.conn.execute("PRAGMA user_version").fetchone()[0] == 51
        # Rows survive; missing choices take the historical values.
        array = solar_arrays.list_arrays(healed)[0]
        assert array["code"] == "PV-1"
        assert array["fault_ratio_pct"] == 50
        assert array["underperforming_ratio_pct"] == 80
        unit = ups_units.list_ups(healed)[0]
        assert unit["code"] == "UP-1"
        assert unit["battery_health_floor_pct"] == 70
        assert defibrillators.list_defibrillators(healed)[0]["check_interval_days"] == 30
    finally:
        healed.close()
