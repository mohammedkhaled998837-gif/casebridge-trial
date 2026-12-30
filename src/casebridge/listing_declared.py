"""Declared lister spec parsing: signatures, filters and spec strings.

Split from ``listing`` at the declaration seam: everything here turns
a domain's declared ``table|order|params`` spec, signature tokens and
filter declaration into validated structures, refusing malformed
declarations at import. Execution lives in ``listing``.
"""

import inspect
from typing import Any

from .entries import Record

ListFilter = tuple[Any, ...]


_ANNOTATIONS = {
    "str?": "str | None",
    "int?": "int | None",
    "bool?": "bool | None",
    "str": "str",
    "int": "int",
    "bool": "bool",
    "object": "object",
}


def _declared_signature(params: str) -> inspect.Signature:
    parameters = [
        inspect.Parameter("store", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation="Store")
    ]
    for token in params.split():
        positional = token.startswith("+")
        name, _, rest = token.lstrip("+").partition(":")
        required = rest.endswith("!")
        rest = rest.rstrip("!")
        code, eq, default_text = rest.partition("=")
        if code not in _ANNOTATIONS or not name.isidentifier():
            raise ValueError(f"bad lister param declaration: {token!r}")
        if required and eq:
            raise ValueError(f"bad lister param declaration: {token!r}")
        default: Any = inspect.Parameter.empty if required else None
        if eq:
            if default_text not in ("False", "True"):
                raise ValueError(f"bad lister param declaration: {token!r}")
            default = default_text == "True"
        kind = (
            inspect.Parameter.POSITIONAL_OR_KEYWORD
            if positional
            else inspect.Parameter.KEYWORD_ONLY
        )
        parameters.append(
            inspect.Parameter(name, kind, default=default, annotation=_ANNOTATIONS[code])
        )
    return inspect.Signature(parameters, return_annotation="list[dict[str, Any]]")


def _resolve_filters(filters: tuple[ListFilter, ...], values: Record) -> tuple[ListFilter, ...]:
    resolved = []
    for entry in filters:
        kind = entry[0]
        if kind == "fixed":
            resolved.append(entry)
            continue
        index = 1 if kind in ("day", "moment") else 2
        reference = entry[index]
        if not isinstance(reference, str):
            raise ValueError(f"lister filter value must name a parameter: {entry!r}")
        negated = reference.startswith("not:")
        name = reference[4:] if negated else reference
        if name not in values:
            raise ValueError(f"lister filter names unknown parameter: {entry!r}")
        value = not values[name] if negated else values[name]
        resolved.append((*entry[:index], value, *entry[index + 1 :]))
    return tuple(resolved)


_FILTER_KINDS = frozenset(
    {
        "choice",
        "parent",
        "parent_only",
        "eq",
        "truthy",
        "fixed",
        "unless",
        "day",
        "moment",
        "language",
        "parent_clause",
        "clause_monday",
        "csv_choice",
        "csv_member",
        "clause_date",
        "clause_bool",
        "clause_date_next",
        "text",
    }
)


def _validate_filters(filters: tuple[ListFilter, ...], signature: inspect.Signature) -> None:
    """Refuse malformed declarations at import, not at call time."""
    names = set(signature.parameters) - {"store"}
    for entry in filters:
        if not entry or entry[0] not in _FILTER_KINDS:
            raise ValueError(f"unknown lister filter: {entry!r}")
        if entry[0] == "fixed":
            continue
        index = 1 if entry[0] in ("day", "moment") else 2
        if len(entry) <= index or not isinstance(entry[index], str):
            raise ValueError(f"lister filter value must name a parameter: {entry!r}")
        name = entry[index].removeprefix("not:")
        if name not in names:
            raise ValueError(f"lister filter names unknown parameter: {entry!r}")


# Declared filter strings: ``filters="choice:status;day:as_of"`` names
# each filter once instead of a tuple per filter. Tokens are
# ``kind:field:...`` separated by ``;`` (clauses come last and may
# contain spaces); a parameter defaults to its column, and choice
# constants follow the string in token order, e.g.
# ``filters=("choice:status;day:as_of", STATUSES)``. Malformed
# declarations refuse at import, exactly as tuple declarations do.
def _declared_filters(filters: str | tuple[Any, ...]) -> tuple[ListFilter, ...]:
    if isinstance(filters, str):
        spec, constants = filters, ()
    elif filters and isinstance(filters[0], str):
        spec, constants = filters[0], filters[1:]
    else:
        return filters
    parsed: list[ListFilter] = []
    used = 0

    def bad(token: str) -> ValueError:
        return ValueError(f"bad lister filter declaration: {token!r}")

    def name(value: str, token: str) -> str:
        if not value.removeprefix("not:").isidentifier():
            raise bad(token)
        return value

    def column(value: str, token: str) -> str:
        if not all(part.isidentifier() for part in value.split(".")):
            raise bad(token)
        return value

    for token in spec.split(";") if spec else []:
        kind, _, rest = token.partition(":")
        fields = rest.split(":") if rest else []
        if kind in ("choice", "csv_choice", "csv_member"):
            if not 1 <= len(fields) <= 2 or used >= len(constants):
                raise bad(token)
            choices: Any = constants[used]
            used += 1
            if not isinstance(choices, tuple) or not all(
                isinstance(choice, str) for choice in choices
            ):
                raise bad(token)
            col = column(fields[0], token)
            param = name(fields[1], token) if len(fields) == 2 else col
            entry: ListFilter = (kind, col, param, choices)
            if kind != "choice" or param != col:
                entry = (*entry, param)
            parsed.append(entry)
        elif kind in ("eq", "truthy", "language"):
            if not 1 <= len(fields) <= 2:
                raise bad(token)
            col = column(fields[0], token)
            param = name(fields[1], token) if len(fields) == 2 else col
            parsed.append((kind, col, param, param) if kind == "language" else (kind, col, param))
        elif kind in ("day", "moment"):
            if len(fields) > 1:
                raise bad(token)
            parsed.append((kind, name(fields[0], token) if fields else "as_of"))
        elif kind == "parent":
            if len(fields) == 2:
                col = param = name(fields[0], token)
                table = fields[1]
            elif len(fields) == 3:
                col, param, table = column(fields[0], token), name(fields[1], token), fields[2]
            else:
                raise bad(token)
            if not table.isidentifier():
                raise bad(token)
            parsed.append((kind, col, param, table))
        elif kind == "parent_only":
            if len(fields) != 2 or not fields[0].isidentifier():
                raise bad(token)
            parsed.append((kind, fields[0], name(fields[1], token)))
        elif kind == "fixed":
            if not rest:
                raise bad(token)
            parsed.append((kind, rest))
        elif kind in ("unless", "clause_bool", "clause_date", "clause_monday", "clause_date_next"):
            param, sep, clause = rest.partition(":")
            if param == "not":
                negated, sep, clause = clause.partition(":")
                param = f"not:{negated}"
            if not sep or not clause:
                raise bad(token)
            param = name(param, token)
            parsed.append(
                (kind, clause, param, param)
                if kind.startswith("clause_") and kind != "clause_bool"
                else (kind, clause, param)
            )
        elif kind == "parent_clause":
            parts = rest.split(":", 2)
            if len(parts) != 3 or not parts[1].isidentifier() or not parts[2]:
                raise bad(token)
            parsed.append((kind, parts[2], name(parts[0], token), parts[1]))
        elif kind == "text":
            if len(fields) != 3 or not fields[2].isdigit():
                raise bad(token)
            col = column(fields[0], token)
            param = name(fields[1], token)
            parsed.append((kind, col, param, param, int(fields[2])))
        else:
            raise bad(token)
    if used != len(constants):
        raise ValueError(f"lister filter constants do not match declaration: {spec!r}")
    return tuple(parsed)


def _lister_spec(spec: str) -> tuple[str, str, str]:
    """Split a declared ``table|order|params`` lister spec, strictly.

    The table is a declared table expression (identifier, optional
    alias or join), the order a non-empty declared ordering
    expression, and ``params`` the signature declaration the
    signature parser validates next; statement separators refuse.
    """
    parts = spec.split("|")
    if len(parts) != 3:
        raise ValueError(f"invalid lister spec: {spec!r}")
    table, order, params = parts
    if not table.strip() or not order.strip() or ";" in table + order or "--" in table + order:
        raise ValueError(f"invalid lister spec: {spec!r}")
    return table, order, params
