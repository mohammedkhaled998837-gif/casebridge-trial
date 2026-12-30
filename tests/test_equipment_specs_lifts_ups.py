"""Rounds 26-28 units derive from declared EquipmentSpecs ."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import date
from typing import Any

from casebridge import defibrillators
from casebridge.cli_parser_equipment import add_bespoke_equipment_commands
from casebridge.equipment_common import (
    add_commands,
    attention,
    counts,
    export_queries,
    migrations,
    transfer_columns,
)
from casebridge.equipment_registry import EQUIPMENT_GROUPS
from casebridge.equipment_specs_generators_ev_chargers import SPECS as SPECS27
from casebridge.equipment_specs_lifts_boilers import SPECS as SPECS26
from casebridge.equipment_specs_ups_intruder_alarms import SPECS as SPECS28


def _commands(add_fn: Any) -> dict[str, argparse.ArgumentParser]:
    commands: dict[str, argparse.ArgumentParser] = {}

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog=name)
        commands[name] = parser
        return parser

    add_fn(add)
    return commands


def test_lifts_heating_extra_commands_keep_their_order() -> None:
    names = list(_commands(add_bespoke_equipment_commands))
    assert names.index("boiler-service") == names.index("heating-check") + 1
    assert names.index("defibrillator-consumables") == names.index("defibrillator-check") + 1
    assert len(names) == 26


def test_judged_events_have_no_outcome_and_require_measurements() -> None:
    commands = _commands(lambda add: add_commands(add, SPECS27))
    solar = {action.dest: action for action in commands["solar-reading"]._actions}
    assert "outcome" not in solar
    assert solar["generation_kwh_x10"].required
    assert solar["expected_kwh_x10"].required
    cctv = {action.dest for action in commands["cctv-check"]._actions}
    assert "outcome" not in cctv
    assert "findings_detail" in cctv


def test_ups_aircon_commands_derive_from_specs() -> None:
    commands = _commands(lambda add: add_commands(add, SPECS28))
    assert len(commands) == 24
    assert "report-ups" in commands
    assert "aircon-service-list" in commands


def _columns(migrations_list: list[str], table: str) -> list[str]:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE premises (id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE staff (id INTEGER PRIMARY KEY)")
    for statement in migrations_list:
        conn.execute(statement)
    columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
    conn.close()
    return columns


def test_register_column_orders_are_declared_facts() -> None:
    cctv = _columns(migrations(SPECS27), "cctv_cameras")
    assert cctv.index("status") < cctv.index("retention_target_days")
    solar = _columns(migrations(SPECS27), "solar_arrays")
    assert "test_interval_days" not in solar
    assert solar[-4:] == ["last_reading_on", "note", "created_at", "updated_at"]
    defib = _columns(migrations(SPECS26), "defibrillators")
    assert defib[4:9] == [
        "status",
        "pads_expire_on",
        "battery_expire_on",
        "check_interval_days",
        "last_check_on",
    ]


def test_private_detail_never_exports_but_transfers() -> None:
    for table, (columns, _sql) in export_queries(SPECS26).items():
        assert "location_detail" not in columns, table
        assert "note" not in columns, table
    assert "location_detail" in transfer_columns(SPECS26)["lifts"]
    assert "findings_detail" in transfer_columns(SPECS26)["defibrillator_checks"]


def test_count_keys_keep_their_historical_names() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE premises (id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE staff (id INTEGER PRIMARY KEY)")
    for specs in (SPECS26, SPECS27, SPECS28):
        for statement in migrations(specs):
            conn.execute(statement)
    assert list(counts(SPECS26, conn)) == [
        "lifts_isolated",
        "lift_service_overdue",
        "boilers_isolated",
        "boiler_service_overdue",
        "fridges_quarantined",
        "fridge_warm_latest",
        "defibrillators_not_ready",
        "defibrillator_check_overdue",
        "lift_services",
        "heating_checks",
    ]
    assert "solar_reading_stale" in counts(SPECS27, conn)
    assert "aircon_poor_cooling" in counts(SPECS28, conn)
    conn.close()


def test_defibrillator_attention_skips_not_ready_units(monkeypatch: Any) -> None:
    report = {
        "not_ready": [
            {"defibrillator_id": 1, "code": "AED-1", "status": "not_ready", "ready": False}
        ],
        "check_overdue": [
            {"defibrillator_id": 1, "code": "AED-1", "status": "not_ready", "ready": False},
            {"defibrillator_id": 2, "code": "AED-2", "status": "ready", "ready": True},
            # Stored status lags the derived ready flag (past as-of day
            # or imported row): the ready flag alone decides the skip.
            {"defibrillator_id": 3, "code": "AED-3", "status": "not_ready", "ready": True},
        ],
    }
    monkeypatch.setattr(defibrillators, "defibrillator_report", lambda store, as_of=None: report)
    from casebridge import heating, kitchen_fridges, lifts

    monkeypatch.setattr(
        lifts, "lift_report", lambda store, as_of=None: {"isolated": [], "service_overdue": []}
    )
    monkeypatch.setattr(
        heating,
        "heating_report",
        lambda store, as_of=None: {"isolated": [], "service_overdue": [], "caution": []},
    )
    monkeypatch.setattr(
        kitchen_fridges,
        "fridge_report",
        lambda store, as_of=None: {"quarantined": [], "warm_latest": []},
    )
    items = attention(SPECS26, EQUIPMENT_GROUPS[0][2], None, date(2026, 1, 15))  # type: ignore[arg-type]
    assert [item["message"] for item in items] == [
        "defibrillator AED-1 is not ready",
        "defibrillator AED-2 check is overdue",
        "defibrillator AED-3 check is overdue",
    ]
