"""Declared detail-list queries shared by the domain modules.

Almost every domain list function had the same body: validate the
optional filters in a fixed order, build ``WHERE`` clauses, select ids
in a declared order, then map each id through the domain detail
function. ``detail_list`` is that body once; each domain declares only
its table, detail function, order and filters.

Filters are evaluated in declaration order so validation precedence
matches the hand-written bodies this replaces:

- ``("choice", column, value, choices[, field])`` validated choice filter
- ``("parent", column, value, table)`` parent row must exist
- ``("parent_only", table, value)`` parent check, no clause
- ``("eq", column, value)`` equality filter when not None
- ``("truthy", column, value)`` equality filter when truthy
- ``("fixed", clause)`` unconditional SQL clause
- ``("unless", clause, flag)`` clause unless flag is set
- ``("day", as_of)`` parse the as-of day at this point
- ``("moment", as_of)`` parse the as-of datetime at this point
- ``("language", column, value, field="language")`` validated language filter
- ``("parent_clause", clause, value, table)`` parent check + clause
- ``("clause_monday", clause, value, field)`` clause with a Monday date
- ``("csv_choice", column, value, choices, field)`` choice in a CSV column, empty matches
- ``("csv_member", column, value, choices, field)`` choice in a CSV column, empty does not
- ``("clause_date", clause, value, field)`` clause with a parsed date
- ``("clause_bool", clause, value)`` clause with a 1/0 boolean
- ``("clause_date_next", clause, value, field)`` clause with day after a date
- ``("text", column, value, field, max_len)`` validated text filter

Table, column and clause identifiers come only from module allowlists
in the calling domain; values are bound parameters. When a ``day``
filter is declared the detail callable receives ``as_of=day``;
otherwise it is called with the id alone.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .errors import ValidationError
from .helpers import OptRecord, OptText, Record, StrList, get_row
from .listing_declared import (
    ListFilter,
    _declared_filters,
    _declared_signature,
    _lister_spec,
    _resolve_filters,
    _validate_filters,
)
from .makers import (
    assign_maker as assign_maker,
    cancel_maker as cancel_maker,
    detail_maker as detail_maker,
    report_maker as report_maker,
    retire_maker as retire_maker,
)
from .store import Store
from .validation import parse_date, parse_datetime, require_choice, require_language, require_text


def _table_order(spec: str) -> tuple[str, str]:
    """Split a declared ``table|order`` spec, strictly."""
    parts = spec.split("|")
    if len(parts) != 2:
        raise ValueError(f"invalid list spec: {spec!r}")
    table, declared_order = parts
    if (
        not table.strip()
        or not declared_order.strip()
        or ";" in table + declared_order
        or "--" in table + declared_order
    ):
        raise ValueError(f"invalid list spec: {spec!r}")
    return table, declared_order


# Effective dates for events, never the scheduled dates of plans or bookings.
_EVENT_DAY = {
    "client_expense_claims": "expense_on",
    "matter_disbursements": "incurred_on",
    "utility_bills": "period_end",
    "donations": "received_on",
    "grants": "applied_on",
    "assets": "acquired_on",
    "system_access_grants": "granted_on",
    "asset_audits": "started_on",
    "insurance_claims": "reported_on",
}


def detail_list(
    store: Store,
    spec: str,
    detail: Callable[..., Record],
    filters: tuple[ListFilter, ...] = (),
    *,
    detail_kwargs: OptRecord = None,
    detail_store: bool = False,
) -> list[Record]:
    """List rows of the spec table through ``detail`` with declared filters.

    ``spec`` is ``table|order``. ``detail_kwargs`` are passed to
    every detail call; ``detail_store`` passes the store instead of
    the connection as first argument.
    """
    table, order = _table_order(spec)
    dated = table in _EVENT_DAY or table in (
        "donation_pledges",
        "fundraising_appeals",
        "supplier_contracts",
        "insurance_policies",
        "it_systems",
        "agency_interpreter_bookings",
        "mail_dispatches",
        "translation_jobs",
        "air_monitors",
        "petty_floats",
        "water_outlets",
    )
    status = None
    if dated:
        for entry in filters:
            if entry[:2] == ("choice", "status") and entry[2] is not None:
                status = require_choice(entry[2], "status", entry[3])
        filters = tuple(e for e in filters if e[:2] != ("choice", "status"))
    clauses, params, day = _evaluate(store, filters)
    if day and table in _EVENT_DAY:
        field = _EVENT_DAY[table]
        clauses.append(f"({field} IS NULL OR {field} <= ?)")
        params.append(day.isoformat())
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(f"SELECT id FROM {table}{where} ORDER BY {order}", params).fetchall()
    kwargs = dict(detail_kwargs or {})
    if day is not None:
        kwargs["as_of"] = day
    first = store if detail_store else store.conn
    results = [detail(first, int(row["id"]), **kwargs) for row in rows]
    return results if status is None else [r for r in results if r["status"] == status]


def row_list(
    store: Store,
    spec: str,
    columns: str,
    filters: tuple[ListFilter, ...] = (),
    *,
    group: OptText = None,
    limit: int | None = None,
) -> list[Record]:
    """List ``columns`` of the spec table as row dicts with declared filters."""
    table, order = _table_order(spec)
    clauses, params, _day = _evaluate(store, filters)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    grouped = f" GROUP BY {group}" if group else ""
    limited = " LIMIT ?" if limit is not None else ""
    if limit is not None:
        params = [*params, limit]
    rows = store.conn.execute(
        f"SELECT {columns} FROM {table}{where}{grouped} ORDER BY {order}{limited}", params
    ).fetchall()
    return [dict(row) for row in rows]


# Declared list functions: each domain list wrapper used to repeat the
# same signature-plus-return body. A declaration is one spec string
# ``table|order|params`` plus the filters; filter entries carry the
# parameter *name* where the hand-written body passed the parameter
# value (``"not:name"`` negates), and ``params`` declares the public
# signature the generated function restores exactly (names,
# keyword-only markers, defaults, annotation strings) so
# inspect.signature and CLI derivation see the original contract.
# Param tokens: ``name:annotation`` with annotation codes
# ``str?``/``int?``/``bool?`` for ``X | None`` or a bare type name;
# default ``None`` unless ``!`` (required) or ``=False``/``=True``;
# a leading ``+`` marks a positional parameter after ``store``. A
# malformed spec refuses at import instead of silently misdeclaring.
def _lister(
    run: Callable[..., list[Record]], params: str, filters: tuple[ListFilter, ...] = ()
) -> Callable[..., list[Record]]:
    signature = _declared_signature(params)
    _validate_filters(filters, signature)

    def lister(*args: Any, **kwargs: Any) -> list[Record]:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        values = dict(bound.arguments)
        store = values.pop("store")
        return run(store, values)

    lister.__signature__ = signature  # type: ignore[attr-defined]
    lister.__annotations__ = {
        parameter.name: parameter.annotation for parameter in signature.parameters.values()
    } | {"return": "list[Record]"}
    return lister


def detail_lister(
    spec: str,
    detail: Callable[..., Record],
    filters: str | tuple[Any, ...] = (),
    *,
    detail_store: bool = False,
    detail_kwargs: OptRecord | Callable[[Record], OptRecord] = None,
    detail_from: dict[str, Callable[[Any], Any] | None] | None = None,
) -> Callable[..., list[Record]]:
    """Declare a detail list function; see the declaration note above.

    ``detail_kwargs`` is a fixed mapping, or a function of the bound
    arguments evaluated before the filters, matching the hand-written
    wrapper that computed it as a ``detail_list`` argument.
    ``detail_from`` names declared parameters passed through under
    their own name, through the given checker first (``None`` passes
    the value as given), checked before the filters run.
    """
    table, order, params = _lister_spec(spec)
    declared = _declared_filters(filters)

    def run(store: Store, values: Record) -> list[Record]:
        fixed = detail_kwargs(values) if callable(detail_kwargs) else detail_kwargs
        kwargs = dict(fixed or {})
        for name, checker in (detail_from or {}).items():
            kwargs[name] = checker(values[name]) if checker is not None else values[name]
        return detail_list(
            store,
            f"{table}|{order}",
            detail,
            _resolve_filters(declared, values),
            detail_kwargs=kwargs,
            detail_store=detail_store,
        )

    return _lister(run, params, declared)


def row_lister(
    spec: str,
    columns: str,
    filters: str | tuple[Any, ...] = (),
    *,
    group: OptText = None,
    limit: int | None = None,
    derive: Callable[[Record, Any], None] | None = None,
) -> Callable[..., list[Record]]:
    """Declare a row list function; see the declaration note above.

    ``derive`` is the per-row derived-fields step the hand-written
    wrappers ran after the query: it receives each row and the
    declared day (parsed from the ``day`` filter's parameter after
    the query, today when omitted; ``None`` when no day is declared)
    and adds its fields in place.
    """
    table, order, params = _lister_spec(spec)
    declared = _declared_filters(filters)
    day_param = next((entry[1] for entry in declared if entry[0] == "day"), None)

    def run(store: Store, values: Record) -> list[Record]:
        rows = row_list(
            store,
            f"{table}|{order}",
            columns,
            _resolve_filters(declared, values),
            group=group,
            limit=limit,
        )
        if derive is not None:
            day = None
            if day_param is not None:
                raw = values[day_param]
                day = parse_date(raw, day_param) if raw is not None else date.today()
            for entry in rows:
                derive(entry, day)
        return rows

    return _lister(run, params, declared)


def _evaluate(
    store: Store, filters: tuple[ListFilter, ...]
) -> tuple[list[str], list[Any], date | datetime | None]:
    clauses: StrList = []
    params: list[Any] = []
    day: date | datetime | None = None
    for entry in filters:
        kind = entry[0]
        if kind == "day":
            day = (
                parse_date(entry[1], entry[2] if len(entry) > 2 else "as_of")
                if entry[1] is not None
                else date.today()
            )
        elif kind == "moment":
            day = (
                parse_datetime(entry[1], "as_of")
                if entry[1] is not None
                else datetime.now(timezone.utc)
            )
        elif kind == "fixed":
            clauses.append(entry[1])
        elif kind == "unless":
            if not entry[2]:
                clauses.append(entry[1])
        elif kind == "parent_only":
            get_row(store.conn, entry[1], entry[2])
        elif entry[2] is None or (kind == "truthy" and not entry[2]):
            continue
        elif kind == "choice":
            clauses.append(f"{entry[1]} = ?")
            params.append(
                require_choice(entry[2], entry[4] if len(entry) > 4 else entry[1], entry[3])
            )
        elif kind == "language":
            clauses.append(f"{entry[1]} = ?")
            params.append(require_language(entry[2], entry[3] if len(entry) > 3 else "language"))
        elif kind == "csv_choice":
            area = require_choice(entry[2], entry[4], entry[3])
            clauses.append(f"({entry[1]} = '' OR ',' || {entry[1]} || ',' LIKE ?)")
            params.append(f"%,{area},%")
        elif kind == "csv_member":
            area = require_choice(entry[2], entry[4], entry[3])
            clauses.append(f"(',' || {entry[1]} || ',' LIKE ?)")
            params.append(f"%,{area},%")
        elif kind == "clause_date":
            clauses.append(entry[1])
            params.append(parse_date(entry[2], entry[3]).isoformat())
        elif kind == "clause_date_next":
            clauses.append(entry[1])
            params.append((parse_date(entry[2], entry[3]) + timedelta(days=1)).isoformat())
        elif kind == "text":
            clauses.append(f"{entry[1]} = ?")
            params.append(require_text(entry[2], entry[3], max_len=entry[4]))
        elif kind == "clause_bool":
            clauses.append(entry[1])
            params.append(1 if entry[2] else 0)
        elif kind == "parent_clause":
            get_row(store.conn, entry[3], entry[2])
            clauses.append(entry[1])
            params.append(entry[2])
        elif kind == "clause_monday":
            monday = parse_date(entry[2], entry[3])
            if monday.weekday() != 0:
                raise ValidationError(f"{entry[3]} must be a Monday")
            clauses.append(entry[1])
            params.append(monday.isoformat())
        elif kind == "parent":
            get_row(store.conn, entry[3], entry[2])
            clauses.append(f"{entry[1]} = ?")
            params.append(entry[2])
        elif kind in ("eq", "truthy"):
            clauses.append(f"{entry[1]} = ?")
            params.append(entry[2])
        else:
            raise ValueError(f"unknown list filter {kind!r}")
    return clauses, params, day
