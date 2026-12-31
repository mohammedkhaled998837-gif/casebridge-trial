"""Shared equipment lifecycle engine driven by one spec per domain.

Equipment rounds each repeated the same seven lifecycle bodies per
domain: detail with derived isolation flags, add, record event,
decommission, list, list events and report. Every fact those bodies
need is declared once in the domain's ``EquipmentSpec`` (see
equipment_common); this engine derives each body from it, so the
copies cannot drift. A domain module keeps its own docstring and
installs the seven public names its spec declares:

    install(globals(), SPECS[0])

Rounds 32-40 use the plain test shape: judgements and the available
aggregate are declared in the spec. Rounds 29-31 are bespoke (verb,
direct-finding flags, text fields, domain judgements); their domain
modules pass ``LifecycleHooks`` declaring only the genuinely
domain-specific logic -- derived detail flags, cross-field and pass
checks, the isolation rule and the report shape -- while the engine
owns the shared skeleton. Rounds 26-28 predate that shape further
(judged no-outcome events, retire, readiness statuses, expiry
dates); their extra facts are declared in the spec and their
judgements as hooks, so the same skeleton serves them too.

Bound functions keep the original names, signatures (including
keyword-only arguments and defaults) and error messages. Operations
only: each item states its limits, the next event due date derives
from the last recorded event, a failed outcome or an isolating fault
takes the item out of service until a later passing event returns
it, and location/defects detail never appear in reports.
"""

import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from . import helpers, history, national, validation
from .declared import label_map
from .entries import Conn, Record, StrList
from .equipment_common import EquipmentSpec
from .equipment_hooks import LifecycleHooks as LifecycleHooks
from .equipment_lifecycle import (
    OUTCOMES as OUTCOMES,
    _check_kwargs,
    _label,
    _required,
    _within as _within,
    add,
    detail,
    record,
)
from .equipment_signatures import signatures
from .errors import StateError
from .store import Store

STATUSES = ("in_use", "out_of_service", "decommissioned")
_NEVER = label_map(
    """
test: never_tested
inspect: never_inspected
examine: never_examined
check: never_checked
calibrate: never_calibrated
service: never_serviced
log: never_logged
    """
)

Detail = Callable[..., Record]
Bound = tuple[Detail, Detail, Detail, Detail, Callable[..., list[Record]], Detail, Detail]

_MISSING: Any = object()


def _resolve_id(
    name: str, spec: EquipmentSpec, positional: Any, kwargs: Record, allowed: tuple[str, ...]
) -> Any:
    """Resolve the positional-or-keyword item id as the original
    hand-written function would: multiple values first, then unknown
    keywords, then a missing id named by its real parameter name."""
    if spec.id_arg in kwargs and positional is not _MISSING:
        raise TypeError(f"{name}() got multiple values for argument '{spec.id_arg}'")
    _check_kwargs(name, kwargs, (*allowed, spec.id_arg))
    if positional is not _MISSING:
        return positional
    if spec.id_arg in kwargs:
        return kwargs.pop(spec.id_arg)
    raise TypeError(f"{name}() missing 1 required positional argument: '{spec.id_arg}'")


def decommission(
    spec: EquipmentSpec,
    store: Store,
    actor: str,
    item_id: int,
    hooks: LifecycleHooks | None = None,
    **kwargs: Any,
) -> Record:
    name = spec.functions[1]
    _check_kwargs(name, kwargs, ("note",))
    _required(name, kwargs, ("note",))
    actor = helpers.require_actor(actor)
    note = validation.require_text(kwargs["note"], "note", max_len=500)
    with store.write() as conn:
        row = helpers.get_row(conn, spec.table, item_id)
        if row["status"] == spec.terminal_status:
            raise StateError(f"{_label(spec)} {item_id} already {spec.terminal_status}")
        history.remember(conn, spec.table, row)
        conn.execute(
            f"UPDATE {spec.table} SET status = ?, note = ?, updated_at = ? WHERE id = ?",
            (spec.terminal_status, note, helpers.now_iso(), item_id),
        )
        verb = name.split("_", 1)[0]
        helpers.audit(conn, actor, f"{spec.audit_base}.{verb}", spec.table, item_id, "")
        return detail(spec, conn, item_id, hooks=hooks)


def list_items(
    spec: EquipmentSpec,
    store: Store,
    hooks: LifecycleHooks | None = None,
    _day: date | None = None,
    **kwargs: Any,
) -> list[Record]:
    name = spec.functions[2]
    _check_kwargs(
        name, kwargs, ("status", *spec.list_filters, *(("as_of",) if spec.list_as_of else ()))
    )
    status = kwargs.get("status")
    if status is not None:
        status = validation.require_choice(status, "status", spec.statuses)
    choices = dict(spec.text_choices)
    filters: Record = {}
    for field in spec.list_filters:
        value = kwargs.get(field)
        if value is not None and field in choices:
            value = validation.require_choice(value, field, choices[field])
        filters[field] = value
    if _day is not None:
        day = _day
    else:
        as_of = kwargs.get("as_of")
        day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    clauses: StrList = []
    params: list[Any] = []
    for field, value in filters.items():
        if value:
            clauses.append(f"{field} = ?")
            params.append(value)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(
        f"SELECT id FROM {spec.table} {where} ORDER BY code", params
    ).fetchall()
    items = [detail(spec, store.conn, int(r["id"]), as_of=day, hooks=hooks) for r in rows]
    return [item for item in items if status is None or item["status"] == status]


def list_events(
    spec: EquipmentSpec, store: Store, hooks: LifecycleHooks | None = None, **kwargs: Any
) -> list[Record]:
    _check_kwargs(spec.list_events_fn, kwargs, (spec.id_arg,))
    _required(spec.list_events_fn, kwargs, (spec.id_arg,))
    item_id = kwargs[spec.id_arg]
    register = helpers.get_row(store.conn, spec.table, item_id)
    columns = ["id", spec.id_arg, spec.by_field, spec.on_field]
    for group in spec.event_order:
        if group == "outcome":
            columns.append(spec.outcome_field)
        elif group == "metrics":
            columns.extend(metric for metric, _default in spec.metrics)
        elif group == "flags":
            columns.extend(spec.flag_columns)
    columns += ["created_at", "updated_at"]
    rows = store.conn.execute(
        f"SELECT {', '.join(columns)} FROM {spec.test_table} WHERE {spec.id_arg} = ? "
        f"ORDER BY {spec.on_field}, id",
        (item_id,),
    ).fetchall()
    events = [helpers.row_dict(r) for r in rows]
    if hooks is not None and hooks.event_extra is not None:
        for event in events:
            hooks.event_extra(event, register)
    return events


def report(
    spec: EquipmentSpec, store: Store, hooks: LifecycleHooks | None = None, **kwargs: Any
) -> Record:
    name = spec.functions[3]
    _check_kwargs(name, kwargs, ("as_of", *((spec.report_due_arg,) if spec.report_due_arg else ())))
    due_within_days = spec.report_due_default
    if spec.report_due_arg:
        due_within_days = validation.require_int(
            kwargs.get(spec.report_due_arg, spec.report_due_default),
            spec.report_due_arg,
            minimum=0,
            maximum=spec.report_due_max,
        )
    as_of = kwargs.get("as_of")
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    if hooks is not None and hooks.entry_keys:
        entry_keys = hooks.entry_keys
    else:
        entry_keys = (
            spec.id_arg,
            "code",
            "status",
            *(field for field, _default in spec.fields),
            spec.last_field,
            f"next_{spec.noun}_due_on",
            f"{spec.noun}_overdue",
            "latest_outcome",
            *(f"latest_{metric}" for metric, _default in spec.metrics),
            *(key for key, _limit, _is_minimum in spec.judgements),
            *spec.flag_keys,
            f"{spec.noun}s",
        )
    entries = [
        {key: item["id"] if key == spec.id_arg else item[key] for key in entry_keys}
        for item in list_items(spec, store, hooks=hooks, _day=day)
    ]
    horizon = day + timedelta(days=due_within_days)
    in_use = [e for e in entries if e["status"] == spec.sound_status]
    result: Record = {"as_of": day.isoformat(), spec.report_entries_key or spec.table: entries}
    unsound = hooks.unsound_predicate if hooks is not None else None
    result[spec.unsound_status] = [
        e
        for e in entries
        if (unsound(e) if unsound is not None else e["status"] == spec.unsound_status)
    ]

    def advisory() -> None:
        if spec.has_outcome and "advisory" in spec.outcome_choices:
            result["advisory"] = [
                e
                for e in entries
                if e.get("latest_outcome") == "advisory" and e["status"] == spec.sound_status
            ]

    def hook_buckets() -> None:
        if hooks is not None and hooks.buckets:
            for key, predicate in hooks.buckets:
                if predicate is None:
                    result[key] = [e for e in entries if e[key]]
                else:
                    result[key] = [e for e in entries if predicate(e)]
        elif hooks is None:
            for key in (*(k for k, _limit, _is_minimum in spec.judgements), *spec.flag_keys):
                result[key] = [e for e in entries if e[key]]

    if spec.advisory_after_buckets:
        hook_buckets()
        advisory()
    else:
        advisory()
        hook_buckets()
    if spec.report_overdue:
        overdue_key = spec.report_overdue_key or f"{spec.due_noun or spec.noun}_overdue"
        result[overdue_key] = [e for e in entries if e[overdue_key]]
    aggregate = hooks.aggregate if hooks is not None else None
    if aggregate is None and spec.available_key:
        aggregate = (
            spec.available_key,
            lambda _entries, use: sum(
                math.prod(int(e[field]) for field in spec.aggregate_fields) for e in use
            ),
            "before_due",
        )
    if aggregate is not None and aggregate[2] == "before_due":
        result[aggregate[0]] = aggregate[1](entries, in_use)
    if hooks is not None and hooks.due_bucket is not None:
        due_key, due_predicate = hooks.due_bucket
        result[due_key] = due_predicate(entries, day, horizon)
    elif spec.report_due_arg:
        result["due_within"] = [
            e
            for e in entries
            if e[f"next_{spec.due_noun or spec.noun}_due_on"]
            and day.isoformat()
            <= str(e[f"next_{spec.due_noun or spec.noun}_due_on"])
            <= horizon.isoformat()
            and e["status"] != spec.terminal_status
        ]
    never_key = spec.never_key or _NEVER[spec.verb]
    if spec.never_by_count:
        result[never_key] = [
            e for e in entries if e[f"{spec.noun}s"] == 0 and e["status"] != spec.terminal_status
        ]
    else:
        result[never_key] = [
            e for e in entries if e[spec.last_field] is None and e["status"] != spec.terminal_status
        ]
    if aggregate is not None and aggregate[2] == "after_never":
        result[aggregate[0]] = aggregate[1](entries, in_use)
    if hooks is not None:
        for key, function in hooks.aggregates:
            result[key] = function(entries, in_use)
    if spec.table in ("water_heaters", "fuel_tanks"):
        result.update(national.notice("report-" + spec.table.replace("_", "-")))
    return result


def bind(spec: EquipmentSpec, hooks: LifecycleHooks | None = None) -> Bound:
    """Bind the seven public lifecycle functions for one domain spec.

    Order: detail, add, record event, decommission, list, list
    events, report -- the order install() binds their names in.
    """
    if len(spec.field_ranges) != len(spec.fields) or len(spec.metric_ranges) != len(spec.metrics):
        raise ValueError(f"{spec.singular} spec declares no lifecycle facts to bind")
    if hooks is None and not (spec.judgements and spec.available_key):
        raise ValueError(f"{spec.singular} spec declares no lifecycle facts to bind")

    detail_name = spec.detail_name
    record_allowed = (
        spec.by_field,
        *((spec.outcome_field,) if spec.has_outcome else ()),
        spec.on_field,
        *(metric for metric, _default in spec.metrics),
        *spec.flag_columns,
        spec.detail_field,
        "note",
    )

    def bound_detail(
        conn: Conn, item_id: Any = _MISSING, *, as_of: Any = _MISSING, **kwargs: Any
    ) -> Any:
        if spec.id_arg in kwargs and item_id is not _MISSING:
            raise TypeError(f"{detail_name}() got multiple values for argument '{spec.id_arg}'")
        if as_of is not _MISSING and not spec.detail_as_of:
            raise TypeError(f"{detail_name}() got an unexpected keyword argument 'as_of'")
        resolved = _resolve_id(detail_name, spec, item_id, kwargs, ())
        return detail(spec, conn, resolved, as_of=None if as_of is _MISSING else as_of, hooks=hooks)

    def bound_add(store: Store, actor: str, **kwargs: Any) -> Any:
        return add(spec, store, actor, hooks=hooks, **kwargs)

    def bound_record(store: Store, actor: str, item_id: Any = _MISSING, **kwargs: Any) -> Any:
        resolved = _resolve_id(spec.record_fn, spec, item_id, kwargs, record_allowed)
        return record(spec, store, actor, resolved, hooks=hooks, **kwargs)

    def bound_decommission(store: Store, actor: str, item_id: Any = _MISSING, **kwargs: Any) -> Any:
        resolved = _resolve_id(spec.functions[1], spec, item_id, kwargs, ("note",))
        return decommission(spec, store, actor, resolved, hooks=hooks, **kwargs)

    def bound_list(store: Store, **kwargs: Any) -> Any:
        return list_items(spec, store, hooks=hooks, **kwargs)

    def bound_list_events(store: Store, **kwargs: Any) -> Any:
        return list_events(spec, store, hooks=hooks, **kwargs)

    def bound_report(store: Store, **kwargs: Any) -> Any:
        return report(spec, store, hooks=hooks, **kwargs)

    functions: list[Callable[..., Any]] = [
        bound_detail,
        bound_add,
        bound_record,
        bound_decommission,
        bound_list,
        bound_list_events,
        bound_report,
    ]
    sigs = signatures(spec)
    for function, name in zip(functions, _bound_names(spec), strict=True):
        function.__name__ = name
        function.__qualname__ = name
        function.__signature__ = sigs[name]  # type: ignore[attr-defined]
    return tuple(functions)  # type: ignore[return-value]


def _bound_names(spec: EquipmentSpec) -> StrList:
    """The seven public names a spec binds, in bind() order."""
    return [
        spec.detail_name,
        spec.functions[0],
        spec.record_fn,
        spec.functions[1],
        spec.functions[2],
        spec.list_events_fn,
        spec.functions[3],
    ]


def install(namespace: Record, spec: EquipmentSpec, hooks: LifecycleHooks | None = None) -> None:
    """Bind the seven lifecycle functions into a domain module namespace.

    The names come from the spec itself, so a domain module declares
    no name tuple that could drift from its spec; a name already
    defined in the namespace is refused rather than overwritten.
    """
    names = _bound_names(spec)
    for name in names:
        if name in namespace:
            raise ValueError(f"{name} already defined in module namespace")
    for name, function in zip(names, bind(spec, hooks), strict=True):
        namespace[name] = function
