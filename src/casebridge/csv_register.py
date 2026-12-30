"""Shared CSV register query builder.

Every register export is the same shape: an allowlisted column tuple and
``SELECT <columns> FROM <table> ORDER BY id``. Declaring both by hand in
each round module duplicated the column list and invited drift between
the tuple and the SQL; register_query derives the SQL from the columns
so the two can never disagree. Columns are declared once, as one
space-separated string. Table and column names are code-level
allowlists, validated as plain identifiers before interpolation.
"""

import re

from .declared import logical_lines

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


def register_query(table: str, columns: str) -> tuple[tuple[str, ...], str]:
    """Return (columns, SELECT) for one register table."""
    names = tuple(columns.split())
    if not _IDENTIFIER.match(table):
        raise ValueError(f"invalid register table: {table!r}")
    if (
        not names
        or len(set(names)) != len(names)
        or not all(_IDENTIFIER.match(name) for name in names)
    ):
        raise ValueError(f"invalid register columns for {table}: {columns!r}")
    return names, f"SELECT {', '.join(names)} FROM {table} ORDER BY id"


def register_queries(block: str) -> dict[str, tuple[tuple[str, ...], str]]:
    """Parse register declarations, one ``entity[=table]: columns`` row each.

    The table defaults to the entity name. Entities must be plain
    identifiers and unique; malformed rows refuse at import. Indented
    lines continue the previous row.
    """
    result: dict[str, tuple[tuple[str, ...], str]] = {}
    for line in logical_lines(block):
        head, separator, columns = line.partition(": ")
        entity, equals, table = head.partition("=")
        if equals and not table:
            raise ValueError(f"malformed or duplicate register row {line!r}")
        table = table or entity
        if not separator or not columns or not _IDENTIFIER.match(entity) or entity in result:
            raise ValueError(f"malformed or duplicate register row {line!r}")
        result[entity] = register_query(table, columns)
    if not result:
        raise ValueError("register block declares no rows")
    return result
