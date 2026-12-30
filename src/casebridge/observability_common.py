"""Shared health-count builders.

Equipment rounds contribute the same counts per domain — units out of
service, units with an overdue event, and optionally its event-table
row count — and every round module used to copy the same SQL per
domain. The domain table below is the only per-round data; the SQL
lives here. Table names are code-level allowlists, validated as plain
identifiers. Bespoke rounds (29-32) name their event differently
(inspection, calibration, check) and may add one extra count or drop
the overdue count; ``CountSpec`` carries those facts.

Earlier rounds (8-25) declare bespoke counts instead: each entry is a
``"key: tail"`` row where ``tail`` is what follows
``SELECT COUNT(*) FROM`` (table, joins, filters), or a full ``SELECT``
for the few aggregate sums. ``declared_counts`` runs them in order.
"""

import re
from dataclasses import dataclass

from .declared import key_rows, logical_lines
from .entries import Conn, Counts, OptText, StrList

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
# (table, singular key prefix, test table to count or None)
Domain = tuple[str, str, str | None]


@dataclass(frozen=True)
class CountSpec:
    """One domain's health counts; defaults are the test-round shape."""

    table: str
    prefix: str  # overdue key is f"{prefix}_{noun}_overdue"
    tests: OptText = None  # event table to row-count, if any
    noun: str = "test"
    interval_field: str = "test_interval_days"
    last_field: str = "last_test_on"
    overdue: bool = True
    # Extra (key, SQL) counts declared by the round, after the overdue
    # count (round-29 fuel bund adequacy replaces its overdue count).
    extra: tuple[tuple[str, str], ...] = ()
    # Earlier rounds count a differently named status (not_ready,
    # fault, isolated, quarantined) and may fix the overdue window in
    # days instead of deriving it from the register interval
    # (round-26 defibrillators, round-27 solar stale readings).
    status: str = "out_of_service"
    overdue_key: str = ""  # empty derives f"{prefix}_{noun}_overdue"
    overdue_sql: str = ""  # empty derives the interval-based SQL


def _overdue_sql(spec: CountSpec) -> str:
    return (
        f"SELECT COUNT(*) FROM {spec.table} WHERE status != 'decommissioned'"
        f" AND ({spec.last_field} IS NULL"
        f" OR date({spec.last_field}, '+' || {spec.interval_field} || ' days')"
        " < date('now'))"
    )


def equipment_counts_detailed(conn: Conn, domains: tuple[CountSpec, ...]) -> Counts:
    """Return out-of-service / event-overdue / event-row counts."""
    pairs: list[tuple[str, str]] = []
    for spec in domains:
        identifiers = (
            spec.table,
            spec.prefix,
            spec.noun,
            spec.interval_field,
            spec.last_field,
            spec.status,
        )
        if not all(_IDENTIFIER.match(name) for name in identifiers):
            raise ValueError(f"invalid equipment domain: {spec.table!r}/{spec.prefix!r}")
        pairs.append(
            (
                f"{spec.table}_{spec.status}",
                f"SELECT COUNT(*) FROM {spec.table} WHERE status = '{spec.status}'",
            )
        )
        if spec.overdue:
            pairs.append(
                (
                    spec.overdue_key or f"{spec.prefix}_{spec.noun}_overdue",
                    spec.overdue_sql or _overdue_sql(spec),
                )
            )
        pairs.extend(spec.extra)
    for spec in domains:
        if spec.tests is not None:
            if not _IDENTIFIER.match(spec.tests):
                raise ValueError(f"invalid test table: {spec.tests!r}")
            pairs.append((spec.tests, f"SELECT COUNT(*) FROM {spec.tests}"))
    return {key: int(conn.execute(sql).fetchone()[0]) for key, sql in pairs}


# "health_key: SQL tail after SELECT COUNT(*) FROM", or a full SELECT
DeclaredCount = str


def declared_counts(conn: Conn, specs: tuple[DeclaredCount, ...]) -> Counts:
    """Run declared bespoke counts in order, preserving key order.

    Specs are code-level allowlists, never user input; keys must be
    plain identifiers, unique, and queries single statements.
    """
    seen: set[str] = set()
    result: Counts = {}
    for spec in specs:
        key, separator, query = spec.partition(": ")
        if not separator:
            raise ValueError(f"malformed count row {spec!r}; want 'key: tail'")
        if not _IDENTIFIER.match(key) or key in seen:
            raise ValueError(f"invalid or duplicate count key: {key!r}")
        seen.add(key)
        if not query.strip() or ";" in query:
            raise ValueError(f"invalid count query for {key!r}")
        sql = query if query.startswith("SELECT ") else f"SELECT COUNT(*) FROM {query}"
        result[key] = int(conn.execute(sql).fetchone()[0])
    return result


def equipment_counts(conn: Conn, domains: tuple[Domain, ...]) -> Counts:
    """Return out-of-service / test-overdue / test-row counts per domain."""
    return equipment_counts_detailed(
        conn,
        tuple(
            CountSpec(table=table, prefix=singular, tests=tests)
            for table, singular, tests in domains
        ),
    )


def gauge_rows(block: str) -> tuple[tuple[str, str], ...]:
    """Parse gauge declarations, one ``key: help`` row per line.

    Keys must be plain identifiers and unique, help non-empty; a
    malformed or duplicate row fails at import, never silently.
    """
    return tuple(
        key_rows(
            logical_lines(block, wrap=False),
            "gauge",
            want="'key: help'",
            empty="gauge block declares no rows",
            key_pattern=_IDENTIFIER,
        )
    )


_COUNT_TOKEN = re.compile(
    r"@(today|![a-z][a-z0-9_]*|[a-z][a-z0-9_]*(?:\+[a-z][a-z0-9_]*)*)(?![\w+\-])"
)


def _expand_count_query(key: str, query: str) -> str:
    """Expand count shorthand: ``@today``, ``@status``, ``@a+b``, ``@!x``.

    ``@today`` is ``date('now')``; a bare status word is
    ``status = 'word'``, ``+`` joins an ``IN`` list and ``!`` negates.
    After a table alias (``a.@open``) the expansion keeps the alias:
    ``a.status = 'open'``. Anything else after ``@`` refuses, so a
    typo cannot reach SQL.
    """

    def replace(match: re.Match[str]) -> str:
        word = match.group(1)
        if word == "today":
            return "date('now')"
        if word.startswith("!"):
            return f"status != '{word[1:]}'"
        words = word.split("+")
        if len(words) == 1:
            return f"status = '{words[0]}'"
        joined = ", ".join(f"'{word}'" for word in words)
        return f"status IN ({joined})"

    in_quote = False
    index = 0
    while index < len(query):
        char = query[index]
        if char == "'":
            if in_quote and query[index + 1 : index + 2] == "'":
                index += 1
            else:
                in_quote = not in_quote
        elif char == "@" and in_quote:
            raise ValueError(f"malformed count shorthand for {key!r}: {query!r}")
        index += 1
    expanded = _COUNT_TOKEN.sub(replace, query)
    if "@" in expanded:
        raise ValueError(f"malformed count shorthand for {key!r}: {query!r}")
    return expanded


def count_rows(block: str) -> tuple[str, ...]:
    """Parse declared count rows, one ``key: tail`` per line.

    A row may wrap onto deeper-indented lines. Keys must be plain
    identifiers and unique and queries single statements, matching
    ``declared_counts``; malformed rows refuse at import. The
    ``@status``/``@today`` shorthand (see ``_expand_count_query``)
    expands here, so returned rows are plain SQL tails.
    """
    logical: StrList = []
    base_indent: int | None = None
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        indent = len(raw) - len(raw.lstrip())
        if base_indent is None:
            base_indent = indent
        if logical and indent > base_indent:
            logical[-1] += " " + line
        else:
            if ";" in line.partition(": ")[2]:
                raise ValueError(f"malformed or duplicate count row {line!r}; want 'key: tail'")
            logical.append(line)
    parsed = key_rows(
        logical,
        "count",
        want="'key: tail'",
        empty="count block declares no rows",
        key_pattern=_IDENTIFIER,
    )
    for line in logical:
        if ";" in line.partition(": ")[2]:
            raise ValueError(f"malformed count row {line!r}; single statement only")
    return tuple(f"{key}: {_expand_count_query(key, query)}" for key, query in parsed)
