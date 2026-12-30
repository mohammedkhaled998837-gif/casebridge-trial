"""Shared equipment-round builders driven by one declared spec per domain.

Equipment rounds each repeated the same seven units per domain: CLI
parser commands, dispatch handlers, schema migration DDL, CSV register
queries, transfer table columns, attention buckets and health counts.
Every fact those units need (names, fields, defaults, limits, faulty
part) is declared once in an ``EquipmentSpec`` in the round registry
module; the builders below derive each unit from it, so the copies
cannot drift.

Rounds 33-40 use the plain test shape; their domain lifecycle bodies
(detail/add/record/decommission/list/report) are likewise derived from
the spec by equipment_engine, using the lifecycle fields below.
Rounds 29-32 are bespoke: the
event verb/noun differs (inspect, examine, calibrate, check), register
rows may carry a text field, event flags may be direct findings rather
than inverted part failures, help text is hand-written, and attention
buckets / health counts carry round-specific facts. Those differences
are declared in the optional spec fields; defaults preserve the
33-40 behaviour exactly. Their lifecycle bodies are also derived by
equipment_engine, with the genuinely domain-specific judgements
(derived flags, pass checks, isolation rule, report shape) declared
as hooks in each domain module.

Rounds 26-28 predate that shape further: judged events with no
outcome (or a self-test verdict), required measurements, retire
instead of decommission, register column orders that differ, date
fields on the register, and counted statuses other than
out-of-service. Their seven units derive from the spec too, via the
order/command/detail fields below, and their lifecycle bodies
derive from the spec plus domain hooks in equipment_engine.

The registry declares data only and never imports the domain modules:
``store`` imports ``schema``, so a registry importing domains (which
import ``store``) would be a cycle. Handlers and attention receive the
domain modules from their round module, aligned with the specs.
"""

from __future__ import annotations

import argparse
from datetime import date
from types import ModuleType
from typing import TYPE_CHECKING

from .attention_common import Item, equipment_attention
from .csv_register import register_query
from .entries import Conn, Counts, Record, StrList
from .equipment_spec import Add as Add, EquipmentSpec as EquipmentSpec, Handlers as Handlers
from .equipment_spec_parse import parse_specs as parse_specs
from .observability_common import CountSpec, equipment_counts_detailed

if TYPE_CHECKING:
    from .store import Store


def _helps(spec: EquipmentSpec) -> tuple[str, ...]:
    if spec.helps:
        return spec.helps
    return (
        f"register a {spec.label}",
        f"record a {spec.label} test outcome",
        f"decommission a {spec.label}",
        f"list {spec.labels} with derived state",
        f"list tests for one {spec.label}",
        f"out-of-service and test-overdue {spec.labels}",
    )


def add_commands(add: Add, specs: tuple[EquipmentSpec, ...], *, only: tuple[int, ...] = ()) -> None:
    """Register the six equipment commands for each spec.

    ``only`` registers a subset by command index, so a round with an
    extra hand-written command between spec commands (round-26
    boiler service, defibrillator consumables) keeps its order.
    """
    for spec in specs:
        helps = _helps(spec)
        names = spec.command_names
        if not only or 0 in only:
            _add_command(add, spec, names[0], helps[0])
        if not only or 1 in only:
            _event_command(add, spec, names[1], helps[1])
        if not only or 2 in only:
            _decommission_command(add, spec, names[2], helps[2])
        if not only or 3 in only:
            _list_command(add, spec, names[3], helps[3])
        if not only or 4 in only:
            _event_list_command(add, spec, names[4], helps[4])
        if not only or 5 in only:
            _report_command(add, spec, names[5], helps[5])


def _add_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument("--code", required=True)
    for group in spec.add_order:
        if group == "premises":
            p.add_argument("--premises-id", type=int)
        elif group == "location":
            p.add_argument("--location-detail")
        elif group == "text":
            for text_name, _text_default in spec.text_fields:
                p.add_argument(f"--{text_name.replace('_', '-')}")
        elif group == "fields":
            for field_name, _default in spec.fields:
                p.add_argument(
                    f"--{field_name.replace('_', '-')}",
                    type=int,
                    required=field_name in spec.required_fields,
                )
        elif group == "dates":
            for date_name in spec.date_fields:
                p.add_argument(f"--{date_name.replace('_', '-')}")
        elif group == "interval":
            p.add_argument(f"--{spec.interval_field.replace('_', '-')}", type=int)
        elif group == "last":
            p.add_argument(f"--{spec.last_field.replace('_', '-')}")
    p.add_argument("--note")


def _event_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument(spec.id_arg, type=int)
    for group in spec.event_arg_order:
        if group == "by":
            p.add_argument(f"--{spec.by_field.replace('_', '-')}", type=int, required=True)
        elif group == "outcome":
            p.add_argument(f"--{spec.outcome_field.replace('_', '-')}", required=True)
        elif group == "on":
            p.add_argument(f"--{spec.on_field.replace('_', '-')}")
        elif group == "metrics":
            for metric_name, _default in spec.metrics:
                p.add_argument(
                    f"--{metric_name.replace('_', '-')}",
                    type=int,
                    required=metric_name in spec.required_metrics,
                )
        elif group == "flags":
            for cli_dest, _column, _invert in spec.flag_table:
                p.add_argument(f"--{cli_dest.replace('_', '-')}", action="store_true")
    p.add_argument(f"--{spec.detail_field.replace('_', '-')}")
    p.add_argument("--note")


def _decommission_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument(spec.id_arg, type=int)
    p.add_argument("--note", required=True)


def _list_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument("--status")
    for filter_name in spec.list_filters:
        p.add_argument(f"--{filter_name.replace('_', '-')}")
    if spec.list_as_of:
        p.add_argument("--as-of")


def _event_list_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument(spec.id_arg, type=int)


def _report_command(add: Add, spec: EquipmentSpec, name: str, help_text: str) -> None:
    p = add(name, help_text)
    p.add_argument("--as-of")
    if spec.report_due_arg:
        p.add_argument(f"--{spec.report_due_arg.replace('_', '-')}", type=int)


def _value(args: argparse.Namespace, name: str, default: int, or_mode: bool) -> int:
    value: int | None = getattr(args, name)
    if or_mode:
        return value or default
    return value if value is not None else default


def _domain_handlers(
    spec: EquipmentSpec, module: ModuleType, store: Store, actor: str, args: argparse.Namespace
) -> Handlers:
    add_fn, dec_fn, list_fn, report_fn = spec.functions

    def do_add() -> object:
        kwargs: Record = {
            "code": args.code,
            "premises_id": args.premises_id,
            "location_detail": args.location_detail or "",
        }
        for text_name, text_default in spec.text_fields:
            kwargs[text_name] = getattr(args, text_name) or text_default
        for name, default in spec.fields:
            if name in spec.add_raw_fields or name in spec.required_fields:
                kwargs[name] = getattr(args, name)
            else:
                or_mode = spec.add_or and name not in spec.add_none_fields
                kwargs[name] = _value(args, name, default, or_mode)
        for date_name in spec.date_fields:
            kwargs[date_name] = getattr(args, date_name)
        if "interval" in spec.add_order:
            kwargs[spec.interval_field] = _value(
                args, spec.interval_field, spec.interval, spec.add_or
            )
        if "last" in spec.add_order:
            kwargs[spec.last_field] = getattr(args, spec.last_field)
        kwargs["note"] = args.note or ""
        return getattr(module, add_fn)(store, actor, **kwargs)

    def do_event() -> object:
        kwargs: Record = {
            spec.by_field: getattr(args, spec.by_field),
            spec.on_field: getattr(args, spec.on_field),
        }
        if "outcome" in spec.event_order:
            kwargs[spec.outcome_field] = getattr(args, spec.outcome_field)
        for name, default in spec.metrics:
            if name in spec.required_metrics:
                kwargs[name] = getattr(args, name)
            else:
                kwargs[name] = _value(args, name, default, False)
        for cli_dest, column, invert in spec.flag_table:
            flag = getattr(args, cli_dest)
            kwargs[column] = not flag if invert else flag
        kwargs[spec.detail_field] = getattr(args, spec.detail_field) or ""
        kwargs["note"] = args.note or ""
        return getattr(module, spec.record_fn)(store, actor, getattr(args, spec.id_arg), **kwargs)

    def do_list() -> object:
        kwargs: Record = {"status": args.status}
        for name in spec.list_filters:
            kwargs[name] = getattr(args, name)
        if spec.list_as_of:
            kwargs["as_of"] = args.as_of
        return getattr(module, list_fn)(store, **kwargs)

    def do_report() -> object:
        kwargs: Record = {"as_of": args.as_of}
        if spec.report_due_arg:
            kwargs[spec.report_due_arg] = (
                getattr(args, spec.report_due_arg) or spec.report_due_default
            )
        return getattr(module, report_fn)(store, **kwargs)

    names = spec.command_names
    return {
        names[0]: do_add,
        names[1]: do_event,
        names[2]: lambda: getattr(module, dec_fn)(
            store, actor, getattr(args, spec.id_arg), note=args.note
        ),
        names[3]: do_list,
        names[4]: lambda: getattr(module, spec.list_events_fn)(
            store, **{spec.id_arg: getattr(args, spec.id_arg)}
        ),
        names[5]: do_report,
    }


def handlers(
    specs: tuple[EquipmentSpec, ...],
    modules: tuple[ModuleType, ...],
    store: Store,
    actor: str,
    args: argparse.Namespace,
) -> Handlers:
    """Dispatch table for one equipment round; modules align with specs."""
    merged: Handlers = {}
    for spec, module in zip(specs, modules, strict=True):
        merged.update(_domain_handlers(spec, module, store, actor, args))
    return merged


def _register_ddl(spec: EquipmentSpec) -> str:
    interval = spec.schema_default(spec.interval_field, spec.interval)
    segments = {
        "text": "".join(
            f"            {name} TEXT NOT NULL DEFAULT '{default}',\n"
            for name, default in spec.text_fields
        ),
        "fields": "".join(
            f"            {name} INTEGER NOT NULL,\n"
            if name in spec.required_fields
            else f"            {name} INTEGER NOT NULL DEFAULT "
            f"{spec.schema_default(name, default)},\n"
            for name, default in spec.fields
        ),
        "dates": "".join(f"            {name} TEXT,\n" for name in spec.date_fields),
        "status": f"            status TEXT NOT NULL DEFAULT '{spec.status_default}',\n",
        "interval": f"            {spec.interval_field} INTEGER NOT NULL DEFAULT {interval},\n",
        "last": f"            {spec.last_field} TEXT, note TEXT NOT NULL DEFAULT '',\n",
    }
    body = "".join(segments[group] for group in spec.register_order)
    if "last" not in spec.register_order:
        body += "            note TEXT NOT NULL DEFAULT '',\n"
    return (
        f"\n        CREATE TABLE {spec.table} (\n"
        "            id INTEGER PRIMARY KEY,\n"
        "            code TEXT NOT NULL UNIQUE, premises_id INTEGER REFERENCES premises(id),\n"
        "            location_detail TEXT NOT NULL DEFAULT '',\n"
        f"{body}"
        "            created_at TEXT NOT NULL,\n"
        "            updated_at TEXT NOT NULL\n"
        "        )\n        "
    )


def _event_ddl(spec: EquipmentSpec) -> str:
    segments = {
        "outcome": f"            {spec.outcome_field} TEXT NOT NULL DEFAULT 'pass',\n",
        "metrics": "".join(
            f"            {name} INTEGER NOT NULL DEFAULT {spec.schema_default(name, default)},\n"
            for name, default in spec.metrics
        ),
        "flags": "".join(
            f"            {column} INTEGER NOT NULL DEFAULT {1 if invert else 0},\n"
            for _cli, column, invert in spec.flag_table
        ),
    }
    body = "".join(segments[group] for group in spec.event_order)
    return (
        f"\n        CREATE TABLE {spec.test_table} (\n"
        "            id INTEGER PRIMARY KEY,\n"
        f"            {spec.id_arg} INTEGER NOT NULL REFERENCES {spec.table}(id),\n"
        f"            {spec.by_field} INTEGER NOT NULL REFERENCES staff(id),\n"
        f"            {spec.on_field} TEXT NOT NULL,\n"
        f"{body}"
        f"            {spec.detail_field} TEXT NOT NULL DEFAULT '',"
        " note TEXT NOT NULL DEFAULT '',\n"
        "            created_at TEXT NOT NULL,\n"
        "            updated_at TEXT NOT NULL\n"
        "        )\n        "
    )


def migrations(specs: tuple[EquipmentSpec, ...]) -> StrList:
    """Schema migration statements: register table, index, event table, index."""
    statements: StrList = []
    for spec in specs:
        statements.append(_register_ddl(spec))
        statements.append(f"CREATE INDEX idx_{spec.table} ON {spec.table}(id)")
        statements.append(_event_ddl(spec))
        statements.append(f"CREATE INDEX idx_{spec.test_table} ON {spec.test_table}(id)")
    return statements


def _columns(spec: EquipmentSpec, *, private: bool) -> tuple[str, str]:
    """(register columns, event columns); private detail only when asked."""
    register_groups = {
        "text": " ".join(name for name, _default in spec.text_fields),
        "fields": " ".join(name for name, _default in spec.fields),
        "dates": " ".join(spec.date_fields),
        "status": "status",
        "interval": spec.interval_field,
        "last": spec.last_field,
    }
    event_groups = {
        "outcome": spec.outcome_field,
        "metrics": " ".join(name for name, _default in spec.metrics),
        "flags": " ".join(column for _cli, column, _invert in spec.flag_table),
    }
    register_parts = [
        "id code premises_id",
        "location_detail" if private else "",
        *(register_groups[group] for group in spec.register_order),
        "note" if private else "",
        "created_at updated_at",
    ]
    event_parts = [
        f"id {spec.id_arg} {spec.by_field} {spec.on_field}",
        *(event_groups[group] for group in spec.event_order),
        spec.detail_field if private else "",
        "note" if private else "",
        "created_at updated_at",
    ]
    register = " ".join(part for part in register_parts if part)
    events = " ".join(part for part in event_parts if part)
    return register, events


def export_queries(specs: tuple[EquipmentSpec, ...]) -> dict[str, tuple[tuple[str, ...], str]]:
    """CSV register queries; private detail never exports."""
    queries: dict[str, tuple[tuple[str, ...], str]] = {}
    for spec in specs:
        register, events = _columns(spec, private=False)
        queries[spec.table] = register_query(spec.table, register)
        queries[spec.test_table] = register_query(spec.test_table, events)
    return queries


def transfer_columns(specs: tuple[EquipmentSpec, ...]) -> dict[str, tuple[str, ...]]:
    """Transfer-bundle column allowlists, private detail included."""
    columns: dict[str, tuple[str, ...]] = {}
    for spec in specs:
        register, events = _columns(spec, private=True)
        columns[spec.table] = tuple(register.split())
        columns[spec.test_table] = tuple(events.split())
    return columns


def attention(
    specs: tuple[EquipmentSpec, ...], modules: tuple[ModuleType, ...], store: Store, day: date
) -> list[Item]:
    """Attention items for one equipment round; modules align with specs."""
    items: list[Item] = []
    for spec, module in zip(specs, modules, strict=True):
        buckets = spec.buckets or (
            ("out_of_service", "high", "is out of service"),
            ("test_overdue", "medium", "test is overdue"),
            (spec.faulty[0], "low", spec.faulty[1]),
        )
        equipment_attention(
            items,
            getattr(module, spec.functions[3])(store, as_of=day),
            area=spec.attention_area or spec.table,
            label=spec.label,
            id_key=spec.id_arg,
            buckets=buckets,
            isolated_status=spec.attention_isolated,
            no_skip=spec.attention_no_skip,
            skip_flags=spec.attention_skip_flags,
            skip_statuses=spec.attention_skip_statuses,
            skip_unless_flags=spec.attention_skip_unless_flags,
        )
    return items


def counts(specs: tuple[EquipmentSpec, ...], conn: Conn) -> Counts:
    """Health counts for one equipment round."""
    return equipment_counts_detailed(
        conn,
        tuple(
            CountSpec(
                table=spec.table,
                prefix=spec.count_prefix or spec.id_arg.removesuffix("_id"),
                tests=spec.test_table if spec.count_tests else None,
                noun=spec.noun,
                interval_field=spec.interval_field,
                last_field=spec.last_field,
                overdue=spec.count_overdue,
                extra=spec.count_extra,
                status=spec.count_status,
                overdue_key=spec.count_overdue_key,
                overdue_sql=spec.count_overdue_sql,
            )
            for spec in specs
        ),
    )
