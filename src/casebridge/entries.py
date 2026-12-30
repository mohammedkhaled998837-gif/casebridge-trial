"""Report-entry helpers: projection, grouping and due derivation."""

import sqlite3
from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from .errors import ValidationError

Record = dict[str, Any]
Conn = sqlite3.Connection
Row = sqlite3.Row
Counts = dict[str, int]
StrList = list[str]
OptRecord = Record | None
OptText = str | None


def project(entry: Record, spec: str) -> Record:
    """Project declared fields from a row dict, in declared order.

    Each token is a field name, or ``output=field`` to rename. A
    missing field raises KeyError exactly as subscripting did.
    """
    out: Record = {}
    for token in spec.split():
        name, sep, field = token.partition("=")
        out[name] = entry[field if sep else name]
    return out


def project_all(entries: list[Record], spec: str) -> list[Record]:
    """Project every entry with one declared spec, in entry order."""
    return [project(entry, spec) for entry in entries]


def group_entries(
    entries: list[Record], key: str, *, where: tuple[str, Any] | None = None
) -> dict[str, int]:
    """Count report entries by one field, in first-seen order.

    ``where=(field, value)`` counts only entries whose field equals
    the value, exactly as the hand-written ``by_x`` loops did.
    """
    counts: dict[str, int] = {}
    for entry in entries:
        if where is not None and entry[where[0]] != where[1]:
            continue
        name = str(entry[key])
        counts[name] = counts.get(name, 0) + 1
    return counts


def field_totals(entries: list[Record], field: str, keys: str) -> dict[str, int]:
    """Count entries per declared field value, in declared order.

    ``keys`` is a space-separated declaration; every key is present
    with zero when nothing matches, exactly as the hand-written
    ``sum(1 for e in entries if e[field] == key)`` totals did.
    Malformed declarations (empty, duplicate or non-identifier keys)
    refuse.
    """
    declared = keys.split()
    if (
        not declared
        or len(set(declared)) != len(declared)
        or not all(key.isidentifier() for key in declared)
        or not field.isidentifier()
    ):
        raise ValidationError(f"invalid field_totals declaration: {field!r} {keys!r}")
    totals = dict.fromkeys(declared, 0)
    for entry in entries:
        value = entry[field]
        if isinstance(value, str) and value in totals:
            totals[value] += 1
    return totals


def flag_totals(entries: list[Record], flags: str) -> dict[str, int]:
    """Count entries per declared boolean flag, in declared order.

    ``flags`` is a space-separated declaration of entry keys; each
    count is exactly ``sum(1 for e in entries if e[flag])``.
    Malformed declarations (empty, duplicate or non-identifier
    flags) refuse.
    """
    declared = flags.split()
    if (
        not declared
        or len(set(declared)) != len(declared)
        or not all(flag.isidentifier() for flag in declared)
    ):
        raise ValidationError(f"invalid flag_totals declaration: {flags!r}")
    totals = dict.fromkeys(declared, 0)
    for entry in entries:
        for flag in declared:
            if entry[flag]:
                totals[flag] += 1
    return totals


def derive_due(
    entry: Record,
    day: date,
    spec: str,
    *,
    terminal: str = "retired",
    active: tuple[str, ...] | None = None,
) -> date | None:
    """Derive next-due and overdue flags on a detail entry in place.

    ``spec`` is ``last_field interval due_key overdue_key`` where
    interval is a field name on ``entry`` or a fixed day count. The
    due date is the last recorded date plus the interval, never typed
    in; with no last date it is ``None`` and the entry counts overdue
    while live. Live means status in ``active`` when given, else
    status other than ``terminal``. A malformed declaration refuses.
    Returns the due date for further derivation.
    """
    parts = spec.split()
    if len(parts) != 4 or not all(part.isidentifier() or part.isdigit() for part in parts):
        raise ValidationError(f"invalid derive_due spec: {spec!r}")
    last_field, interval, due_key, overdue_key = parts
    last = entry[last_field]
    days = int(interval) if interval.isdigit() else int(entry[interval])
    due = date.fromisoformat(str(last)) + timedelta(days=days) if last else None
    entry[due_key] = due.isoformat() if due else None
    live = entry["status"] in active if active is not None else entry["status"] != terminal
    entry[overdue_key] = bool(live and (due is None or due < day))
    return due


def flagged(entries: list[Record], flag: str) -> list[Record]:
    """Entries whose named flag is truthy, in order."""
    return [entry for entry in entries if entry[flag]]


def matching(entries: list[Record], field: str, value: Any) -> list[Record]:
    """Entries whose named field equals the declared value, in order."""
    return [entry for entry in entries if entry[field] == value]


def or_stored(value: str, row: Mapping[str, Any] | Row, field: str) -> str:
    """The new text when given, else the stored field unchanged."""
    return value or str(row[field])


def field_sum(entries: list[Record], field: str) -> int:
    """Sum one integer field across report entries, in order."""
    return sum(int(entry[field]) for entry in entries)


def status_count(entries: list[Record], status: str) -> int:
    """Count entries whose status equals the declared value."""
    return sum(1 for entry in entries if entry["status"] == status)


def before_day(entry: Mapping[str, Any] | Row, field: str, day: date) -> bool:
    """Whether the entry's stored ISO date field falls before ``day``."""
    return str(entry[field]) < day.isoformat()


def iso_or_none(day: date | None) -> str | None:
    """ISO text for a derived date, or None when there is no date."""
    return day.isoformat() if day else None


def days_since(entry: Mapping[str, Any] | Row, field: str, day: date) -> int:
    """Whole days from the entry's stored ISO date field to ``day``."""
    return (day - date.fromisoformat(str(entry[field]))).days


# Declared entry predicates: report bodies repeated the same
# comprehension shapes (``[e for e in entries if e["status"] == "in_use"
# and e["flag"]]``, ``sum(1 for e in entries if ...)``,
# ``sum(int(e["cents"]) for e in entries if ...)``). A spec is
# space-separated terms, all of which must hold:
#
# - ``field`` / ``!field``: the field is truthy / falsy
# - ``field=value`` / ``field!=value``: equality with a word or integer
# - ``field=v1|v2``: the field is one of the declared values
# - ``field=~`` / ``field!=~``: the field is / is not None
#
# A missing field raises KeyError exactly as subscripting did; a
# malformed declaration refuses instead of silently matching nothing.
_Predicate = tuple[str, str, tuple[Any, ...]]


def _predicate_value(raw: str, spec: str) -> Any:
    if raw == "~":
        return None
    if raw.lstrip("-").isdigit():
        return int(raw)
    if not raw.replace("-", "_").isidentifier():
        raise ValidationError(f"invalid entry predicate: {spec!r}")
    return raw


def _predicate(spec: str) -> list[_Predicate]:
    terms: list[_Predicate] = []
    for token in spec.split():
        if token.startswith("!") and token[1:].isidentifier():
            terms.append((token[1:], "falsy", ()))
            continue
        field, sep, rest = token.partition("!=")
        op = "!="
        if not sep:
            field, sep, rest = token.partition("=")
            op = "="
        if not sep:
            if not token.isidentifier():
                raise ValidationError(f"invalid entry predicate: {spec!r}")
            terms.append((token, "truthy", ()))
            continue
        if not field.isidentifier() or not rest:
            raise ValidationError(f"invalid entry predicate: {spec!r}")
        values = tuple(_predicate_value(part, spec) for part in rest.split("|"))
        if op == "!=" and len(values) > 1:
            raise ValidationError(f"invalid entry predicate: {spec!r}")
        terms.append((field, op, values))
    return terms


def _matches(entry: Record, terms: list[_Predicate]) -> bool:
    for field, op, values in terms:
        value = entry[field]
        if op == "truthy" and not value:
            return False
        if op == "falsy" and value:
            return False
        if op == "=" and values == (None,):
            if value is not None:
                return False
        elif op == "=" and value not in values:
            return False
        if op == "!=" and values == (None,):
            if value is None:
                return False
        elif op == "!=" and value == values[0]:
            return False
    return True


def select(entries: list[Record], spec: str) -> list[Record]:
    """Entries matching every declared predicate term, in order."""
    terms = _predicate(spec)
    if not terms:
        raise ValidationError(f"invalid entry predicate: {spec!r}")
    return [entry for entry in entries if _matches(entry, terms)]


def count(entries: list[Record], spec: str = "") -> int:
    """How many entries match the declared predicate (all when empty)."""
    terms = _predicate(spec)
    return sum(1 for entry in entries if _matches(entry, terms))


def total(entries: list[Record], field: str, spec: str = "") -> int:
    """Sum one integer field over entries matching the predicate."""
    if not field.isidentifier():
        raise ValidationError(f"invalid total field: {field!r}")
    terms = _predicate(spec)
    return sum(int(entry[field]) for entry in entries if _matches(entry, terms))


def percent(
    part: float,
    whole: float,
    *,
    digits: int = 0,
    scale: int = 100,
    empty: float | int | None = None,
) -> float | int | None:
    """``part`` as a percentage of ``whole``, rounded as declared.

    Report bodies repeated ``round(100 * part / whole, 1) if whole
    else empty``; ``empty`` is the declared no-denominator value
    (None, 0.0 or 100.0 at the call sites) and ``digits`` 0 keeps
    the integer rounding the hand-written form used.
    """
    if not whole:
        return empty
    return round(scale * part / whole, digits) if digits else round(scale * part / whole)


def lengths(**lists: Any) -> dict[str, int]:
    """Declared report totals: each named list's length, in order."""
    return {name: len(values) for name, values in lists.items()}


def latest_fields(item: Record, latest: Record | None, spec: str) -> None:
    """Copy declared fields from the latest event onto ``item``.

    Each token is ``field``, ``bool:field``, ``int:field``,
    ``str:field`` or ``tenth:field`` (an ``_x10`` integer shown with
    one decimal), optionally ``=output`` to rename; the default
    output is ``latest_<field>``. With no latest event every output
    is None, exactly as the hand-written conditional copies did.
    Malformed declarations (empty, unknown kind, non-identifier or
    duplicate outputs) refuse instead of silently dropping a field.
    """
    declared: list[tuple[str, str, str]] = []
    for token in spec.split():
        kind, sep, rest = token.partition(":")
        if not sep:
            kind, rest = "raw", token
        field, eq, output = rest.partition("=")
        output = output if eq else f"latest_{field}"
        if (
            kind not in ("raw", "bool", "int", "str", "tenth")
            or not field.isidentifier()
            or not output.isidentifier()
            or output in {seen for _k, _f, seen in declared}
        ):
            raise ValidationError(f"invalid latest_fields spec: {spec!r}")
        declared.append((kind, field, output))
    if not declared:
        raise ValidationError(f"invalid latest_fields spec: {spec!r}")
    for kind, field, output in declared:
        if not latest:
            item[output] = None
        elif kind == "bool":
            item[output] = bool(latest[field])
        elif kind == "int":
            item[output] = int(latest[field])
        elif kind == "str":
            item[output] = str(latest[field])
        elif kind == "tenth":
            item[output] = int(latest[field]) / 10
        else:
            item[output] = latest[field]


def latest_flags(
    item: Record, latest: Record | None, active: bool, spec: str, *limits: int
) -> None:
    """Derive declared boolean flags from the latest event.

    Each token is ``output:condition`` where the condition is
    ``!field`` (the latest flag is off), ``field`` (it is on), or
    ``field<other`` / ``<=`` / ``>`` / ``>=`` comparing the latest
    integer field with an item field, or with ``$`` for the next
    declared limit argument; ``abs:field>$`` compares the absolute
    value. A flag is only true with a latest event on an active
    item, exactly as the hand-written ``bool(latest and active
    and ...)`` derivations did, and the comparison is not evaluated
    otherwise. Malformed declarations refuse.
    """
    declared: list[tuple[str, str, str, str, str]] = []
    used_limits = 0
    for token in spec.split():
        output, sep, condition = token.partition(":")
        absolute = condition.startswith("abs:")
        if absolute:
            condition = condition[4:]
        operator = ""
        field, other = condition, ""
        for candidate in ("<=", ">=", "<", ">"):
            if candidate in condition:
                field, _found, other = condition.partition(candidate)
                operator = candidate
                break
        negate = field.startswith("!")
        if negate:
            field = field[1:]
        if (
            not sep
            or not output.isidentifier()
            or not field.isidentifier()
            or output in {seen for seen, _f, _o, _t, _a in declared}
            or (negate and (operator or absolute))
            or (operator and other != "$" and not other.isidentifier())
            or (absolute and not operator)
        ):
            raise ValidationError(f"invalid latest_flags spec: {spec!r}")
        if other == "$":
            used_limits += 1
        declared.append(
            (output, field, operator, other, "abs" if absolute else "neg" if negate else "")
        )
    if not declared or used_limits != len(limits):
        raise ValidationError(f"invalid latest_flags spec: {spec!r}")
    limit_values = iter(limits)
    resolved: list[tuple[str, str, str, str | int, str]] = [
        (output, field, operator, next(limit_values) if other == "$" else other, mode)
        for output, field, operator, other, mode in declared
    ]
    for output, field, operator, bound_spec, mode in resolved:
        if not latest or not active:
            item[output] = False
            continue
        value = int(latest[field])
        if mode == "neg":
            item[output] = not value
        elif not operator:
            item[output] = bool(value)
        else:
            bound = bound_spec if isinstance(bound_spec, int) else int(item[bound_spec])
            compared = abs(value) if mode == "abs" else value
            item[output] = {
                "<": compared < bound,
                "<=": compared <= bound,
                ">": compared > bound,
                ">=": compared >= bound,
            }[operator]


def row_int(entry: Mapping[str, Any] | Row, field: str) -> int:
    """One integer field of a stored row or report entry."""
    return int(entry[field])


def row_text(entry: Mapping[str, Any] | Row, field: str) -> str:
    """One text field of a stored row or report entry."""
    return str(entry[field])


def row_bool(entry: Mapping[str, Any] | Row, field: str) -> bool:
    """One boolean field of a stored row or report entry."""
    return bool(entry[field])


def report_dict(day: date, **sections: Any) -> Record:
    """A dated report body: ``as_of`` first, then sections in order."""
    return {"as_of": day.isoformat(), **sections}
