"""equipment_common: one spec derives parser, handlers, DDL and registers."""

from __future__ import annotations

import argparse
import sqlite3
import types
from datetime import date
from typing import Any

from casebridge import equipment_common
from casebridge.equipment_common import EquipmentSpec

SPEC = EquipmentSpec(
    singular="test-widget",
    plural="test-widgets",
    id_arg="widget_id",
    fields=(("capacity_kg", 100), ("max_wear_pct", 0)),
    interval=182,
    metrics=(("load_kg", 90), ("wear_pct", 0)),
    flags=("brake", "horn"),
    faulty=("horn_faulty", "horn failed its latest test"),
    functions=("add_widget", "decommission_widget", "list_widgets", "widget_report"),
    count_tests=True,
    schema_overrides=(("test_interval_days", 30),),
)
OR_SPEC = EquipmentSpec(
    singular="old-widget",
    plural="old-widgets",
    id_arg="old_widget_id",
    fields=(("capacity_kg", 100),),
    interval=90,
    metrics=(("load_kg", 90),),
    flags=("brake",),
    faulty=("brake_faulty", "brake failed its latest test"),
    functions=("add_old", "decommission_old", "list_olds", "old_report"),
    add_or=True,
)


def _fake_module(calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]]) -> types.ModuleType:
    module = types.ModuleType("fake_widgets")

    def recorder(name: str) -> Any:
        def call(*args: Any, **kwargs: Any) -> str:
            calls.append((name, args, kwargs))
            return name

        return call

    for name in (
        "add_widget",
        "decommission_widget",
        "list_widgets",
        "widget_report",
        "record_test",
        "list_tests",
    ):
        setattr(module, name, recorder(name))
    return module


def test_parser_commands_and_arguments() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    equipment_common.add_commands(
        lambda name, help_text: sub.add_parser(name, help=help_text), (SPEC,)
    )
    args = parser.parse_args(
        ["test-widget-test", "7", "--tested-by-staff-id", "3", "--outcome", "pass", "--horn-failed"]
    )
    assert args.widget_id == 7 and args.horn_failed and not args.brake_failed
    args = parser.parse_args(["test-widget-add", "--code", "W-1", "--capacity-kg", "0"])
    assert args.capacity_kg == 0 and args.max_wear_pct is None


def test_handler_defaults_none_check_preserves_zero() -> None:
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    args = argparse.Namespace(
        code="W-1",
        premises_id=None,
        location_detail=None,
        capacity_kg=0,
        max_wear_pct=None,
        test_interval_days=None,
        last_test_on=None,
        note=None,
    )
    table = equipment_common.handlers((SPEC,), (_fake_module(calls),), None, "actor", args)  # type: ignore[arg-type]
    assert table["test-widget-add"]() == "add_widget"
    _name, _pos, kwargs = calls[0]
    assert kwargs["capacity_kg"] == 0  # explicit zero kept
    assert kwargs["max_wear_pct"] == 0 and kwargs["test_interval_days"] == 182
    assert kwargs["location_detail"] == "" and kwargs["note"] == ""


def test_handler_defaults_or_mode_replaces_zero() -> None:
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    module = _fake_module(calls)
    module.add_old = lambda *a, **k: calls.append(("add_old", a, k)) or "add_old"  # type: ignore[attr-defined]
    args = argparse.Namespace(
        code="W-2",
        premises_id=None,
        location_detail=None,
        capacity_kg=0,
        test_interval_days=0,
        last_test_on=None,
        note=None,
    )
    table = equipment_common.handlers((OR_SPEC,), (module,), None, "actor", args)  # type: ignore[arg-type]
    assert table["old-widget-add"]() == "add_old"
    _name, _pos, kwargs = calls[0]
    assert kwargs["capacity_kg"] == 100 and kwargs["test_interval_days"] == 90


def test_migrations_registers_and_counts() -> None:
    statements = equipment_common.migrations((SPEC,))
    assert len(statements) == 4
    assert "test_interval_days INTEGER NOT NULL DEFAULT 30" in statements[0]
    assert "CREATE TABLE widget_tests" in statements[2]
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for statement in statements:
        conn.execute(statement)
    conn.execute(
        "INSERT INTO test_widgets (code, status, created_at, updated_at) "
        "VALUES ('W-1', 'out_of_service', 't', 't')"
    )
    result = equipment_common.counts((SPEC,), conn)
    assert result == {"test_widgets_out_of_service": 1, "widget_test_overdue": 1, "widget_tests": 0}
    queries = equipment_common.export_queries((SPEC,))
    assert "location_detail" not in queries["test_widgets"][0]
    assert "defects_detail" not in queries["widget_tests"][0]
    columns = equipment_common.transfer_columns((SPEC,))
    assert "location_detail" in columns["test_widgets"]
    assert "defects_detail" in columns["widget_tests"]


def test_attention_buckets() -> None:
    module = types.ModuleType("fake_widgets")
    module.widget_report = lambda store, as_of: {  # type: ignore[attr-defined]
        "out_of_service": [{"code": "W-1", "status": "out_of_service", "widget_id": 1}],
        "test_overdue": [],
        "horn_faulty": [{"code": "W-2", "status": "in_use", "widget_id": 2}],
    }
    items = equipment_common.attention((SPEC,), (module,), None, date(2026, 12, 27))  # type: ignore[arg-type]
    assert [item["message"] for item in items] == [
        "test widget W-1 is out of service",
        "test widget W-2 horn failed its latest test",
    ]


BESPOKE = EquipmentSpec(
    singular="fuel-tank",
    plural="fuel-tanks",
    id_arg="tank_id",
    fields=(("capacity_litres", 5000), ("reserve_pct", 20)),
    interval=182,
    metrics=(("level_pct", 80),),
    flags=(),
    functions=("add_tank", "decommission_tank", "list_tanks", "tank_report"),
    add_or=True,
    verb="inspect",
    noun="inspection",
    interval_field="inspection_interval_days",
    last_field="last_inspection_on",
    by_field="inspected_by_staff_id",
    on_field="inspected_on",
    record_fn="record_inspection",
    list_events_fn="list_inspections",
    event_table_override="fuel_tank_inspections",
    helps=("register a fuel tank",) * 6,
    text_fields=(("fuel_type", "diesel"),),
    flag_specs=(("leak_detected", "leak_detected", False), ("gauge_failed", "gauge_ok", True)),
    add_none_fields=("reserve_pct",),
    list_filters=("fuel_type",),
    report_due_default=7,
    buckets=(("out_of_service", "high", "is out of service"),),
    count_prefix="fuel_tank",
    count_overdue=False,
    count_extra=(("fuel_tank_bund_inadequate", "SELECT 3"),),
    count_tests=True,
)


def test_bespoke_spec_derives_units() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    equipment_common.add_commands(
        lambda name, help_text: sub.add_parser(name, help=help_text), (BESPOKE,)
    )
    args = parser.parse_args(
        [
            "fuel-tank-inspect",
            "4",
            "--inspected-by-staff-id",
            "2",
            "--outcome",
            "pass",
            "--leak-detected",
        ]
    )
    assert args.tank_id == 4 and args.leak_detected and not args.gauge_failed
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    module = types.ModuleType("fake_tanks")

    def recorder(name: str) -> Any:
        def call(*a: Any, **k: Any) -> str:
            calls.append((name, a, k))
            return name

        return call

    for name in ("add_tank", "list_tanks", "tank_report", "record_inspection"):
        setattr(module, name, recorder(name))
    add_args = argparse.Namespace(
        code="FT-1",
        premises_id=None,
        location_detail=None,
        fuel_type=None,
        capacity_litres=0,
        reserve_pct=0,
        inspection_interval_days=0,
        last_inspection_on=None,
        note=None,
    )
    table = equipment_common.handlers((BESPOKE,), (module,), None, "actor", add_args)  # type: ignore[arg-type]
    table["fuel-tank-add"]()
    kwargs = calls[-1][2]
    assert kwargs["fuel_type"] == "diesel"
    assert kwargs["capacity_litres"] == 5000  # add_or replaces zero
    assert kwargs["reserve_pct"] == 0  # add_none_fields keeps zero
    assert kwargs["inspection_interval_days"] == 182
    event_args = argparse.Namespace(
        tank_id=4,
        inspected_by_staff_id=2,
        outcome="fail",
        inspected_on=None,
        level_pct=None,
        leak_detected=True,
        gauge_failed=False,
        defects_detail=None,
        note=None,
        status=None,
        fuel_type="diesel",
        as_of=None,
        due_within_days=None,
    )
    table = equipment_common.handlers((BESPOKE,), (module,), None, "actor", event_args)  # type: ignore[arg-type]
    table["fuel-tank-inspect"]()
    kwargs = calls[-1][2]
    assert kwargs["leak_detected"] is True and kwargs["gauge_ok"] is True
    assert kwargs["level_pct"] == 80
    table["fuel-tank-list"]()
    assert calls[-1][2]["fuel_type"] == "diesel"
    table["report-fuel-tanks"]()
    assert calls[-1][2]["due_within_days"] == 7
    statements = equipment_common.migrations((BESPOKE,))
    assert "fuel_type TEXT NOT NULL DEFAULT 'diesel'" in statements[0]
    assert "CREATE TABLE fuel_tank_inspections" in statements[2]
    assert "leak_detected INTEGER NOT NULL DEFAULT 0" in statements[2]
    assert "gauge_ok INTEGER NOT NULL DEFAULT 1" in statements[2]
    queries = equipment_common.export_queries((BESPOKE,))
    assert "fuel_type" in queries["fuel_tanks"][0]
    assert "location_detail" not in queries["fuel_tanks"][0]
    conn = sqlite3.connect(":memory:")
    for statement in statements:
        conn.execute(statement)
    result = equipment_common.counts((BESPOKE,), conn)
    assert list(result) == [
        "fuel_tanks_out_of_service",
        "fuel_tank_bund_inadequate",
        "fuel_tank_inspections",
    ]
    assert result["fuel_tank_bund_inadequate"] == 3


def test_lifecycle_spec_facts() -> None:
    spec = EquipmentSpec(
        singular="test-widget",
        plural="test-widgets",
        id_arg="widget_id",
        fields=(("capacity_kg", 100), ("max_wear_pct", 10)),
        interval=182,
        metrics=(("load_kg", 90), ("wear_pct", 0)),
        flags=("brake", "guard", "horn"),
        functions=("add_widget", "decommission_widget", "list_widgets", "widget_report"),
        field_ranges=((1, 1000), (0, 50)),
        metric_ranges=((0, 2000), (0, 100)),
        judgements=(("load_short", "capacity_kg", True), ("worn", "max_wear_pct", False)),
        available_key="available_capacity_kg",
        sound_parts="brake, guard, horn",
    )
    assert spec.audit_base == "widget"
    assert spec.flag_keys == ("brake_failed", "guard_failed", "horn_faulty")
    # Two fields: the first is both aggregate and limit.
    assert spec.aggregate_fields == ("capacity_kg",)
    wide = EquipmentSpec(
        singular="test-panel",
        plural="test-panels",
        id_arg="panel_id",
        fields=(("width_cm", 300), ("height_cm", 300), ("max_gap_mm", 5), ("max_damage", 2)),
        interval=182,
        metrics=(("gap_mm", 2), ("damage", 0)),
        flags=("closer", "latch", "sign"),
        functions=("add_panel", "decommission_panel", "list_panels", "panel_report"),
    )
    # Four fields: aggregate is the product of the two capacity fields.
    assert wide.aggregate_fields == ("width_cm", "height_cm")


def test_spec_derives_plural_id_arg_and_functions() -> None:
    spec = EquipmentSpec(
        singular="test-widget", fields=(("capacity_kg", 100),), interval=182, metrics=(), flags=()
    )
    assert spec.plural == "test-widgets"
    assert spec.id_arg == "test_widget_id"
    assert spec.functions == (
        "add_test_widget",
        "decommission_test_widget",
        "list_test_widgets",
        "test_widget_report",
    )
    explicit = EquipmentSpec(
        singular="ups",
        plural="ups",
        id_arg="unit_id",
        fields=(),
        interval=30,
        metrics=(),
        flags=(),
        functions=("add_unit", "retire_unit", "list_units", "unit_report"),
    )
    assert (explicit.plural, explicit.id_arg) == ("ups", "unit_id")
    assert explicit.functions[0] == "add_unit"
