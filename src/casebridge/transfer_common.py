"""Shared transfer table/column allowlist builder.

Each round declares its export tables as one ``table: col col ...``
row per table; writing every column on its own line duplicated
thousands of lines of pure data across round modules. Rows are parsed
by the strict declared-map parser and every name is then validated as
a plain identifier, since table and column names reach SQL text.
"""

import re

from .declared import split_map

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


def table_columns(block: str) -> dict[str, tuple[str, ...]]:
    """Expand declared ``table: col col`` rows, preserving order."""
    expanded = split_map(block)
    for table, names in expanded.items():
        if not _IDENTIFIER.match(table) or not all(_IDENTIFIER.match(name) for name in names):
            raise ValueError(f"invalid transfer table spec: {table!r}: {names!r}")
    return expanded
