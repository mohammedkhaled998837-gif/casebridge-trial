"""Declarative table specs for the bespoke rounds 8-25.

Each of those rounds used to declare the same table three times: the
schema migration DDL, the CSV register column list and the transfer
column allowlist, with the column names copied into all three. A table
is now declared once in ``schema_vNN``/``tables_vNN`` --
its columns (excluding
the universal ``id``/``created_at``/``updated_at``), its indexes, any
table constraints, and the CSV register columns (private detail
columns stay out of the register, as before) -- and the three units
are derived here. Transfer columns are every declared column in DDL
order; CSV register columns are every column except the declared
private ones and the timestamps (unless a round's register historically
included them).

Columns are declared as space-separated tokens ``name<suffix>``; the
suffix carries the whole DDL shape, which the bespoke rounds repeated
verbatim (``TEXT NOT NULL DEFAULT ''`` alone occurred 220 times):

- ``name`` TEXT, ``name!`` TEXT NOT NULL, ``name!u`` TEXT NOT NULL UNIQUE
- ``name=value`` TEXT NOT NULL DEFAULT 'value' (``name=`` is ``''``;
  value may carry digits, dots and commas, e.g. ``name=90,30,7``)
- ``name#`` INTEGER NOT NULL, ``name#u`` also UNIQUE, ``name#?`` INTEGER,
  ``name#<int>`` INTEGER NOT NULL DEFAULT <int>
- ``name>@table`` INTEGER NOT NULL REFERENCES table(id),
  ``name>@table?`` nullable, ``name>@table!u`` / ``name>@table?u``
  also UNIQUE (not-null / nullable)
- ``name%`` REAL, ``name%!`` REAL NOT NULL

Index entries may carry a ``unique:`` prefix for a UNIQUE index and a
trailing ``WHERE column IS NOT NULL`` / ``WHERE column IN (...)``
partial-index clause, and
constraints may be ``UNIQUE (a, b)`` or a ``CHECK`` over declared
columns joined by IS NOT NULL / OR / AND. ``created=False`` (header
fact ``no_created``) declares a table with no ``created_at`` stamp.

"""

import re
from dataclasses import dataclass

from . import entries
from .csv_register import register_query

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
_INDEX = re.compile(
    r"^([a-z][a-z0-9_]*)\(([^()]*)\)"
    r"(?: WHERE ([a-z][a-z0-9_]*) (?:IS NOT NULL|IN \('[a-z0-9_]+'(?:, '[a-z0-9_]+')*\)))?$"
)
_TOKEN = re.compile(
    r"^(?P<name>[a-z][a-z0-9_]*)(?:"
    r"(?P<text>!u?)?"
    r"|=(?P<default>[A-Za-z0-9_.,]*)"
    r"|#(?P<integer>\?|u|-?\d+)?"
    r"|%(?P<real>!)?"
    r"|>@(?P<ref>[a-z][a-z0-9_]*)(?P<ref_suffix>\?u?|!u)?"
    r")$"
)


def _token_fragment(token: str) -> str:
    """DDL fragment for one ``name<suffix>`` column token."""
    match = _TOKEN.match(token)
    if match is None:
        raise ValueError(f"invalid column token: {token!r}")
    name = match.group("name")
    if match.group("ref") is not None:
        ref = f"REFERENCES {match.group('ref')}(id)"
        suffix = match.group("ref_suffix") or ""
        unique = " UNIQUE" if suffix.endswith("u") else ""
        if suffix.startswith("?"):
            return f"{name} INTEGER{unique} {ref}"
        return f"{name} INTEGER NOT NULL{unique} {ref}"
    if match.group("default") is not None:
        return f"{name} TEXT NOT NULL DEFAULT '{match.group('default')}'"
    if "%" in token:
        return f"{name} REAL NOT NULL" if match.group("real") else f"{name} REAL"
    integer = match.group("integer")
    if integer is not None or "#" in token:
        if integer == "?":
            return f"{name} INTEGER"
        if integer == "u":
            return f"{name} INTEGER NOT NULL UNIQUE"
        if integer:
            return f"{name} INTEGER NOT NULL DEFAULT {integer}"
        return f"{name} INTEGER NOT NULL"
    if match.group("text"):
        unique = " UNIQUE" if match.group("text") == "!u" else ""
        return f"{name} TEXT NOT NULL{unique}"
    return f"{name} TEXT"


def _fragments(columns: str) -> entries.StrList:
    """DDL fragments from the declared column tokens."""
    return [_token_fragment(token) for token in columns.split()]


@dataclass(frozen=True)
class Table:
    """One table: DDL columns, private columns, indexes, constraints.

    ``columns`` holds space-separated ``name<suffix>`` tokens such as
    ``"code!u status=active"`` (see module docstring for the suffixes).
    ``private`` holds the space-separated columns kept out of the CSV
    register (private detail never exports); the register columns
    derive as every other column. ``indexes`` holds
    ``"idx_name(column, column)"`` entries.
    """

    name: str
    columns: str
    private: str = "note"
    indexes: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    csv_timestamps: bool = False
    updated: bool = True  # False: append-only table, no updated_at
    created: bool = True  # False: no created_at stamp either
    entity: str = ""  # CSV register entity name; empty uses the table name
    register: bool = True  # False: no CSV register for this table
    csv_order: str = ""  # explicit register columns when order differs from DDL

    @property
    def column_names(self) -> tuple[str, ...]:
        """Every column in DDL order, including id and timestamps."""
        fragments = _fragments(self.columns)
        names = tuple(fragment.split()[0] for fragment in fragments)
        stamps = tuple(
            stamp
            for stamp, present in (("created_at", self.created), ("updated_at", self.updated))
            if present
        )
        return ("id", *names, *stamps)

    @property
    def csv(self) -> str:
        """CSV register columns: all but private detail and timestamps."""
        if self.csv_order:
            return self.csv_order
        private = set(self.private.split())
        return " ".join(
            name
            for name in self.column_names
            if name not in private
            and (self.csv_timestamps or name not in ("created_at", "updated_at"))
        )


def _validate(table: Table) -> None:
    if not _IDENTIFIER.match(table.name):
        raise ValueError(f"invalid table name: {table.name!r}")
    names = table.column_names
    if len(set(names)) != len(names) or not all(_IDENTIFIER.match(name) for name in names):
        raise ValueError(f"invalid columns for {table.name}: {table.columns!r}")
    private = table.private.split()
    if not all(name in names for name in private):
        raise ValueError(f"private columns not in DDL for {table.name}: {table.private!r}")
    if table.entity and not _IDENTIFIER.match(table.entity):
        raise ValueError(f"invalid register entity for {table.name}: {table.entity!r}")
    if table.csv_order:
        order = table.csv_order.split()
        if (
            len(set(order)) != len(order)
            or not all(name in names for name in order)
            or set(order) & set(private)
        ):
            raise ValueError(f"invalid csv_order for {table.name}: {table.csv_order!r}")
    if table.register and not table.csv.split():
        raise ValueError(f"csv register would be empty for {table.name}")
    index_names: set[str] = set()
    for index in table.indexes:
        match = _INDEX.match(index.removeprefix("unique:"))
        if match is None or match.group(1) in index_names:
            raise ValueError(f"invalid or duplicate index for {table.name}: {index!r}")
        index_names.add(match.group(1))
        indexed = [column.strip() for column in match.group(2).split(",")]
        if match.group(3) is not None:
            indexed.append(match.group(3))
        if not indexed or not all(column in names for column in indexed):
            raise ValueError(f"index on unknown column for {table.name}: {index!r}")
    for constraint in table.constraints:
        match = re.match(r"^UNIQUE ?\(([a-z0-9_, ]+)\)$", constraint)
        if match is not None:
            constrained = [column.strip() for column in match.group(1).split(",")]
            if not constrained or not all(column in names for column in constrained):
                raise ValueError(f"constraint on unknown column for {table.name}: {constraint!r}")
            continue
        check = re.match(
            r"^CHECK \(([a-z][a-z0-9_]* IS NOT NULL)"
            r"(?: (?:OR|AND) [a-z][a-z0-9_]* IS NOT NULL)*\)$",
            constraint,
        )
        if check is None:
            raise ValueError(f"invalid constraint for {table.name}: {constraint!r}")
        checked = [
            word
            for word in re.findall(r"[a-z][a-z0-9_]*", constraint)
            if word not in ("is", "not", "null")
        ]
        if not checked or not all(column in names for column in checked):
            raise ValueError(f"constraint on unknown column for {table.name}: {constraint!r}")


def _check_unique(tables: tuple[Table, ...]) -> None:
    names = [table.name for table in tables]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate table names: {names!r}")
    entities = [table.entity or table.name for table in tables if table.register]
    if len(set(entities)) != len(entities):
        raise ValueError(f"duplicate register entities: {entities!r}")


def migrations(tables: tuple[Table, ...]) -> entries.StrList:
    """Schema migration statements: table DDL then its indexes, in order."""
    _check_unique(tables)
    statements: entries.StrList = []
    for table in tables:
        _validate(table)
        body = ["            id INTEGER PRIMARY KEY,"]
        body.extend(f"            {fragment}," for fragment in _fragments(table.columns))
        if table.created:
            body.append("            created_at TEXT NOT NULL,")
        if table.updated:
            body.append("            updated_at TEXT NOT NULL,")
        if table.constraints:
            body.extend(
                f"            {constraint}" + ("," if index < len(table.constraints) - 1 else "")
                for index, constraint in enumerate(table.constraints)
            )
        else:
            body[-1] = body[-1].removesuffix(",")
        statements.append(
            f"\n        CREATE TABLE {table.name} (\n" + "\n".join(body) + "\n        )\n        "
        )
        for index in table.indexes:
            match = _INDEX.match(index.removeprefix("unique:"))
            if match is None:  # _validate already rejected this
                raise ValueError(f"invalid index for {table.name}: {index!r}")
            unique = "UNIQUE " if index.startswith("unique:") else ""
            where = index[index.index(" WHERE ") :] if match.group(3) else ""
            statements.append(
                f"CREATE {unique}INDEX {match.group(1)} ON {table.name}({match.group(2)}){where}"
            )
    return statements


def export_queries(tables: tuple[Table, ...]) -> dict[str, tuple[tuple[str, ...], str]]:
    """CSV register queries per table, private detail excluded by ``csv``."""
    _check_unique(tables)
    queries: dict[str, tuple[tuple[str, ...], str]] = {}
    for table in tables:
        _validate(table)
        if table.register:
            queries[table.entity or table.name] = register_query(table.name, table.csv)
    return queries


def transfer_columns(
    tables: tuple[Table, ...], order: tuple[str, ...] = ()
) -> dict[str, tuple[str, ...]]:
    """Transfer column allowlist per table, in foreign-key insert order.

    ``order`` overrides declaration order when a round's historical
    insert order differs from its schema order (round 14).
    """
    _check_unique(tables)
    by_name: dict[str, tuple[str, ...]] = {}
    for table in tables:
        _validate(table)
        by_name[table.name] = table.column_names
    if not order:
        return by_name
    if set(order) != set(by_name) or len(order) != len(by_name):
        raise ValueError(f"transfer order does not match tables: {order!r}")
    return {name: by_name[name] for name in order}


def parse_tables(block: str) -> tuple[Table, ...]:
    """Parse table declarations from a block, one table per header.

    ::

        pest_contracts private=contractor_detail,note csv_timestamps
          code!u pest=rodents premises_id>@premises? status=active note=
          index idx_pest_contracts(id)
        journey_stages entity=stages no_register
          map_id>@journey_maps position# name!
          constraint UNIQUE (map_id, position)

    Header tokens after the table name: ``private=a,b`` (``private=``
    for none; omitted keeps the ``note`` default), ``entity=name``,
    ``csv_timestamps``, ``no_register``, ``no_updated``, ``no_created`` and
    ``csv_order=a,b,c``. Indented lines are column tokens (wrapping
    onto four-space lines), ``index`` lines and ``constraint`` lines
    (the rest of the line verbatim). Unknown, duplicated or missing
    facts refuse at import; the derived units validate the rest.
    """
    import textwrap

    tables: list[Table] = []
    current: dict[str, object] | None = None
    columns: entries.StrList = []
    indexes: entries.StrList = []
    constraints: entries.StrList = []

    def finish() -> None:
        if current is None:
            return
        if not columns:
            raise ValueError(f"table {current['name']!r} declares no columns")
        tables.append(
            Table(
                columns=" ".join(columns),
                indexes=tuple(indexes),
                constraints=tuple(constraints),
                **current,  # type: ignore[arg-type]
            )
        )

    logical: entries.StrList = []
    for raw in textwrap.dedent(block).splitlines():
        if raw.startswith("    ") and logical and raw.strip():
            logical[-1] += ("" if logical[-1].endswith(",") else " ") + raw.strip()
        elif raw.strip():
            logical.append(raw)
    for raw in logical:
        if not raw[0].isspace():
            finish()
            columns, indexes, constraints = [], [], []
            head = raw.split()
            if not _IDENTIFIER.match(head[0]):
                raise ValueError(f"malformed table header {raw!r}")
            if any(table.name == head[0] for table in tables):
                raise ValueError(f"duplicate table {head[0]!r}")
            current = {"name": head[0]}
            for fact in head[1:]:
                value: bool | str
                if fact in ("csv_timestamps",):
                    key, value = fact, True
                elif fact == "no_register":
                    key, value = "register", False
                elif fact == "no_updated":
                    key, value = "updated", False
                elif fact == "no_created":
                    key, value = "created", False
                elif fact.startswith("private="):
                    key = "private"
                    value = fact[8:].replace(",", " ")
                    parts = value.split()
                    if len(set(parts)) != len(parts) or not all(
                        _IDENTIFIER.match(part) for part in parts
                    ):
                        raise ValueError(f"malformed private list in {raw!r}")
                elif fact.startswith("entity=") and _IDENTIFIER.match(fact[7:]):
                    key, value = "entity", fact[7:]
                elif fact.startswith("csv_order="):
                    key = "csv_order"
                    value = fact[10:].replace(",", " ")
                    if (
                        not isinstance(value, str)
                        or not value
                        or not all(_IDENTIFIER.match(p) for p in value.split())
                    ):
                        raise ValueError(f"malformed csv_order in {raw!r}")
                else:
                    raise ValueError(f"unknown table fact {fact!r} in {raw!r}")
                if key in current:
                    raise ValueError(f"duplicate table fact {fact!r} in {raw!r}")
                current[key] = value
            continue
        if current is None:
            raise ValueError(f"table fact line before any header: {raw!r}")
        line = raw.strip()
        if line.startswith("index "):
            indexes.append(line[6:])
        elif line.startswith("constraint "):
            constraints.append(line[11:])
        else:
            columns.extend(line.split())
    finish()
    if not tables:
        raise ValueError("table block declares no tables")
    result = tuple(tables)
    _check_unique(result)
    for table in result:
        _validate(table)
    return result
