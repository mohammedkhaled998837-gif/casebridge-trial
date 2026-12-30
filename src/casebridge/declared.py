"""Strict parsers for declared mapping blocks.

Domain modules declare small static maps (checklists per issue area,
categories per dimension, CSV schemas per entity) as one row per key
instead of nested tuple literals. Rows are code-level declarations,
never user input; malformed or duplicate rows refuse at import.
"""

import re

from . import entries

_WORD = re.compile(r"^[a-z0-9_]+$")


def logical_lines(block: str, *, wrap: bool = True) -> entries.StrList:
    """Split a declared block into logical lines.

    Blank lines drop out; with ``wrap`` an indented line continues the
    previous row (joined with one space), otherwise every non-blank
    line is its own row.
    """
    logical: entries.StrList = []
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        if wrap and logical and raw[:1] in (" ", "\t"):
            logical[-1] += " " + line
        else:
            logical.append(line)
    return logical


def key_rows(
    lines: entries.StrList,
    label: str,
    *,
    want: str = "",
    empty: str,
    key_pattern: re.Pattern[str] | None = None,
) -> list[tuple[str, str]]:
    """Parse ``key: rest`` logical lines, refusing malformed rows.

    Keys must be unique and plain identifiers (or match
    ``key_pattern``). Error wording is the caller's: ``label`` names
    the row kind,
    ``want`` the expected shape suffix, ``empty`` the no-rows message.
    """
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for line in lines:
        key, separator, rest = line.partition(": ")
        key_ok = bool(key_pattern.match(key)) if key_pattern else key.isidentifier()
        if not separator or not rest.strip() or not key_ok or key in seen:
            suffix = f"; want {want}" if want else ""
            raise ValueError(f"malformed or duplicate {label} row {line!r}{suffix}")
        seen.add(key)
        rows.append((key, rest))
    if not rows:
        raise ValueError(empty)
    return rows


def _rows(block: str) -> list[tuple[str, str]]:
    return key_rows(logical_lines(block), "declared", empty="declared block has no rows")


def tuple_map(block: str) -> dict[str, tuple[str, ...]]:
    """Parse ``key: item | item`` rows into tuples, in declared order."""
    result: dict[str, tuple[str, ...]] = {}
    for key, rest in _rows(block):
        items = tuple(item.strip() for item in rest.split("|"))
        if not all(items) or len(set(items)) != len(items):
            raise ValueError(f"malformed declared items for {key!r}")
        result[key] = items
    return result


def split_map(block: str) -> dict[str, tuple[str, ...]]:
    """Parse ``key: word word`` rows into word tuples, in declared order."""
    result: dict[str, tuple[str, ...]] = {}
    for key, rest in _rows(block):
        words = tuple(rest.split())
        if not words or not all(_WORD.match(word) for word in words):
            raise ValueError(f"malformed declared words for {key!r}")
        if len(set(words)) != len(words):
            raise ValueError(f"duplicate declared words for {key!r}")
        result[key] = words
    return result


def schema_map(block: str) -> dict[str, tuple[tuple[str, ...], tuple[str, ...]]]:
    """Parse ``key: required words | optional words`` CSV schema rows."""
    result: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
    for key, rest in _rows(block):
        required_text, separator, optional_text = rest.partition("|")
        required = tuple(required_text.split())
        optional = tuple(optional_text.split())
        words = required + optional
        if (
            not separator
            or not required
            or not all(_WORD.match(word) for word in words)
            or len(set(words)) != len(words)
        ):
            raise ValueError(f"malformed declared schema for {key!r}")
        result[key] = (required, optional)
    return result


def label_map(block: str) -> dict[str, str]:
    """Parse ``key: label text`` rows into a label per key, in order."""
    return dict(_rows(block))
