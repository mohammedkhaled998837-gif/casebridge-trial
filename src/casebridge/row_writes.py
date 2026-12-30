"""Row access, writes and audit: declared-field inserts/updates owning
SQL, timestamps and audit rows for every service module."""

import hashlib
import sqlite3
from datetime import date, datetime, timezone
from typing import Any, cast

from . import entries
from .errors import NotFoundError, RuleError, StateError, ValidationError
from .helpers_tables import TABLES


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _bound_value(value: Any) -> Any:
    """Bind date/datetime field values as their ISO text, as callers did."""
    return value.isoformat() if isinstance(value, date) else value


def audit(
    conn: entries.Conn,
    actor: str,
    action: str,
    entity: str,
    entity_id: int,
    detail: str | date = "",
) -> None:
    created = now_iso()
    detail_text = str(_bound_value(detail))
    columns = {row[1] for row in conn.execute("PRAGMA table_info(audit_log)")}
    if "entry_hash" in columns:
        prev_row = conn.execute(
            "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev = prev_row[0] if prev_row and prev_row[0] else "GENESIS"
        entry_hash = hashlib.sha256(
            "|".join((prev, actor, action, entity, str(entity_id), detail_text, created)).encode()
        ).hexdigest()
        conn.execute(
            "INSERT INTO audit_log (actor, action, entity, entity_id, detail,"
            " created_at, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (actor, action, entity, entity_id, detail_text, created, prev, entry_hash),
        )
    else:  # pre-v42 database mid-migration
        conn.execute(
            "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (actor, action, entity, entity_id, detail_text, created),
        )


def _name_exceptions(spec: str) -> dict[str, str]:
    """Parse declared ``table=label;...`` singular-name exceptions.

    A malformed or duplicated declaration refuses at import instead
    of silently shadowing a label.
    """
    names: dict[str, str] = {}
    for token in spec.split(";"):
        table, sep, label = token.partition("=")
        if not sep or not table.isidentifier() or not label or table in names:
            raise ValidationError(f"invalid name exception: {token!r}")
        names[table] = label
    return names


# Human names for tables whose singular form does not derive from
# the table name by the rules in _singular_name below.
_NAME_EXCEPTIONS = _name_exceptions(
    "checklist_template_items=template item;referral_followups=referral follow-up;"
    "volunteer_hours=volunteer hours entry;grant_budgets=grant budget line;"
    "qa_reviews=QA review;qa_review_items=QA review item;qa_actions=QA action;kpis=KPI;"
    "kpi_measurements=KPI measurement;referral_pathway_steps=pathway step;"
    "accreditation_criteria=accreditation criterion;probono_members=pro bono member;"
    "probono_placements=pro bono placement;limitation_entries=limitation diary entry;"
    "absence_handover_items=handover item;cpd_requirements=CPD requirement;"
    "cpd_activities=CPD activity;cpd_goals=CPD goal;it_systems=IT system;"
    "system_access_grants=access grant;transport_batches=transport voucher batch;"
    "lone_work_sessions=lone-working session;lone_work_checkins=lone-working check-in;"
    "waste_bins=confidential-waste bin;waste_collections=confidential-waste collection;"
    "first_aid_equipment=first-aid equipment item;first_aid_checks=first-aid check;"
    "first_aid_uses=first-aid use;fire_equipment=fire equipment item;ppe_items=PPE item;"
    "ppe_issues=PPE issue;pat_appliances=PAT appliance;pat_tests=PAT test;"
    "dse_assessments=DSE assessment;dse_actions=DSE action;"
    "sewage_pumps=sewage pumping station;pallet_racking=pallet racking bay;"
    "sprinkler_tests=fire sprinkler test;extinguisher_tests=fire extinguisher test"
)


def _singular_name(table: str) -> str:
    """Human singular name for a table, for not-found messages."""
    if table in _NAME_EXCEPTIONS:
        return _NAME_EXCEPTIONS[table]
    words = table.split("_")
    last = words[-1]
    if last.endswith("ies"):
        last = last[:-3] + "y"
    elif last.endswith(("ches", "shes", "xes", "sses")):
        last = last[:-2]
    elif last.endswith("s"):
        last = last[:-1]
    words[-1] = last
    return " ".join(words)


def get_row(conn: entries.Conn, table: str, row_id: object) -> entries.Row:
    if table not in TABLES:
        raise ValidationError(f"unknown table: {table}")
    if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id < 1:
        raise ValidationError(f"{table} id must be a positive integer")
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        singular = _singular_name(table)
        raise NotFoundError(f"{singular} {row_id} not found")
    return cast(entries.Row, row)


def row_dict(row: entries.Row) -> entries.Record:
    return dict(row)


def fetch_dict(conn: entries.Conn, table: str, row_id: object) -> entries.Record:
    """Fetch one row as a plain dict; lookup errors are get_row's."""
    return dict(get_row(conn, table, row_id))


def row_name(conn: entries.Conn, table: str, row_id: object) -> str:
    """The named row's ``name`` text; lookup errors are get_row's."""
    return str(get_row(conn, table, int(cast(int, row_id)))["name"])


def last_id(cursor: sqlite3.Cursor) -> int:
    if cursor.lastrowid is None:
        raise ValidationError("insert did not produce a row id")
    return int(cursor.lastrowid)


def _check_columns(table: str, columns: entries.StrList, values: tuple[Any, ...]) -> None:
    if table not in TABLES:
        raise ValidationError(f"unknown table: {table}")
    if len(columns) != len(values):
        raise ValidationError(f"column/value count mismatch for {table}")
    for column in columns:
        if column in ("id", "created_at", "updated_at") or not column.isidentifier():
            raise ValidationError(f"invalid column for {table}: {column}")


def _declared_fields(
    table: str, columns: str, values: tuple[Any, ...], fields: entries.Record
) -> tuple[list[str], tuple[Any, ...]]:
    """Merge the legacy columns/values pair with keyword fields.

    Keyword fields name each column beside its value, so the parallel
    lists cannot drift apart; the positional pair remains only while
    call sites convert, and mixing the two shapes refuses.
    """
    if fields and (columns or values):
        raise ValidationError(f"mixed column declarations for {table}")
    if fields:
        names = list(fields)
        bound = tuple(_bound_value(value) for value in fields.values())
    else:
        names = columns.split()
        bound = tuple(_bound_value(value) for value in values)
    if not names:
        raise ValidationError(f"no columns declared for {table}")
    _check_columns(table, names, bound)
    return names, bound


def insert_fields(
    conn: entries.Conn, table: str, columns: str = "", values: tuple[Any, ...] = (), **fields: Any
) -> int:
    """Insert one row with shared created/updated timestamps; return its id.

    Columns are declared as keyword fields (``name=value``) in
    declaration order; date/datetime values bind as ISO text. No
    audit entry is written; callers that audit
    do so themselves, in their own order relative to any parent-row
    update.
    """
    names, bound = _declared_fields(table, columns, values, fields)
    now = now_iso()
    all_columns = [*names, "created_at", "updated_at"]
    placeholders = ", ".join("?" for _ in all_columns)
    cursor = conn.execute(
        f"INSERT INTO {table} ({', '.join(all_columns)}) VALUES ({placeholders})",
        (*bound, now, now),
    )
    return last_id(cursor)


class _Keep:
    """Conditional update value: keep the stored column unless replaced."""

    def __init__(self, kind: str, value: Any) -> None:
        self.kind = kind
        self.value = value


def keep_empty(value: str) -> _Keep:
    """Update value that keeps the stored text when ``value`` is empty."""
    return _Keep("empty", value)


def keep_none(value: Any) -> _Keep:
    """Update value that keeps the stored column when ``value`` is None."""
    return _Keep("none", value)


def keep_unless(value: Any, when: Any, equals: str) -> _Keep:
    """Update value applied only when ``when`` equals the declared word."""
    return _Keep("unless", (value, when, equals))


def update_fields(
    conn: entries.Conn,
    table: str,
    row_id: object,
    columns: str = "",
    values: tuple[Any, ...] = (),
    **fields: Any,
) -> int:
    """Update fields of one row by id with a fresh ``updated_at``.

    Columns are declared as keyword fields (``name=value``); a
    ``keep_empty``/``keep_none``/``keep_unless`` value keeps the
    stored column unless the declared replacement applies, exactly
    as the hand-written CASE/COALESCE assignments did. No audit
    entry and no fetch: a missing id updates nothing, exactly like
    the hand-written UPDATE this replaces. ``row_id`` is bound as
    given; callers pass ids already validated by ``get_row``.
    Returns the matched-row count for audited callers.
    """
    names, bound = _declared_fields(table, columns, values, fields)
    parts: entries.StrList = []
    params: list[Any] = []
    for column, value in zip(names, bound, strict=True):
        if isinstance(value, _Keep) and value.kind == "empty":
            parts.append(f"{column} = CASE WHEN ? != '' THEN ? ELSE {column} END")
            params.extend((_bound_value(value.value), _bound_value(value.value)))
        elif isinstance(value, _Keep) and value.kind == "unless":
            applied, when, equals = value.value
            parts.append(f"{column} = CASE WHEN ? = ? THEN ? ELSE {column} END")
            params.extend((when, equals, _bound_value(applied)))
        elif isinstance(value, _Keep):
            parts.append(f"{column} = COALESCE(?, {column})")
            params.append(_bound_value(value.value))
        else:
            parts.append(f"{column} = ?")
            params.append(value)
    assignments = ", ".join(parts)
    cursor = conn.execute(
        f"UPDATE {table} SET {assignments}, updated_at = ? WHERE id = ?",
        (*params, now_iso(), row_id),
    )
    return cursor.rowcount


def insert_audited(
    conn: entries.Conn,
    actor: str,
    table: str,
    audit_action: str,
    columns: str = "",
    values: tuple[Any, ...] = (),
    *,
    audit_detail: str | date = "",
    **fields: Any,
) -> int:
    """Insert one row with timestamps and audit it; return only its id.

    For callers that need the id alone (usually to fetch a detail
    view): no stored-row fetch is made.
    """
    row_id = insert_fields(conn, table, columns, values, **fields)
    audit(conn, actor, audit_action, table, row_id, audit_detail)
    return row_id


def insert_row(
    conn: entries.Conn,
    actor: str,
    table: str,
    audit_action: str,
    columns: str = "",
    values: tuple[Any, ...] = (),
    *,
    audit_detail: str | date = "",
    **fields: Any,
) -> entries.Record:
    """Insert one row with timestamps, audit it, return the stored row."""
    row_id = insert_audited(
        conn, actor, table, audit_action, columns, values, audit_detail=audit_detail, **fields
    )
    return row_dict(get_row(conn, table, row_id))


def update_audited(
    conn: entries.Conn,
    actor: str,
    table: str,
    row_id: int,
    audit_action: str,
    columns: str = "",
    values: tuple[Any, ...] = (),
    *,
    audit_detail: str | date = "",
    **fields: Any,
) -> None:
    """Update one row by id with a fresh ``updated_at`` and audit it.

    For callers that discard the stored row: no fetch is made, but
    error precedence and side effects match the old ``update_row``
    exactly — update, then audit, then the fetch's checks (invalid
    id raises ``ValidationError``, a missing id ``NotFoundError``)
    inside the caller's transaction.
    """
    matched = update_fields(conn, table, row_id, columns, values, **fields)
    audit(conn, actor, audit_action, table, row_id, audit_detail)
    if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id < 1:
        raise ValidationError(f"{table} id must be a positive integer")
    if matched == 0:
        raise NotFoundError(f"{_singular_name(table)} {row_id} not found")


def update_row(
    conn: entries.Conn,
    actor: str,
    table: str,
    row_id: int,
    audit_action: str,
    columns: str = "",
    values: tuple[Any, ...] = (),
    *,
    audit_detail: str | date = "",
    **fields: Any,
) -> entries.Record:
    """Update one row by id with a fresh ``updated_at``, audit, return it."""
    update_audited(
        conn,
        actor,
        table,
        row_id,
        audit_action,
        columns,
        values,
        audit_detail=audit_detail,
        **fields,
    )
    return row_dict(get_row(conn, table, row_id))


def parent_fields(
    conn: entries.Conn, entry: entries.Record, table: str, id_field: str, spec: str
) -> None:
    """Copy declared parent fields onto a detail entry as text, in place.

    ``spec`` is space-separated ``field`` or ``field>output`` tokens;
    the parent row is fetched through :func:`get_row` by
    ``int(entry[id_field])`` exactly as the hand-written lookup did,
    so lookup errors are unchanged. A malformed declaration refuses.
    """
    copies: list[tuple[str, str]] = []
    for token in spec.split():
        field, sep, output = token.partition(">")
        if not field.isidentifier() or (sep and not output.isidentifier()):
            raise ValidationError(f"invalid parent_fields spec: {spec!r}")
        copies.append((field, output if sep else field))
    if not copies or not id_field.isidentifier():
        raise ValidationError(f"invalid parent_fields spec: {spec!r}")
    parent = get_row(conn, table, int(entry[id_field]))
    for field, output in copies:
        entry[output] = str(parent[field])


def add_names(conn: entries.Conn, entry: entries.Record, spec: str) -> None:
    """Add declared parent names onto a detail entry, in place.

    ``spec`` is space-separated ``output=table:id_field`` tokens, with
    an optional ``:field`` suffix naming the parent column to copy
    (``name`` by default, e.g. ``full_name`` for persons) and an
    optional ``?`` after ``id_field`` for a nullable reference, which
    adds ``None`` instead of looking the parent up. Each parent is
    fetched through :func:`get_row` by ``int(entry[id_field])``
    exactly as the hand-written lookups did, in declaration order,
    so lookup errors and key order are unchanged. A malformed
    declaration refuses before any name is added.
    """
    declared: list[tuple[str, str, str, bool, str]] = []
    for token in spec.split():
        output, sep, rest = token.partition("=")
        table, colon, tail = rest.partition(":")
        id_field, mark, field = tail.partition(":")
        optional = id_field.endswith("?")
        if optional:
            id_field = id_field[:-1]
        if (
            not sep
            or not colon
            or not output.isidentifier()
            or table not in TABLES
            or not id_field.isidentifier()
            or (mark and not field.isidentifier())
            or output in {seen for seen, _t, _i, _o, _f in declared}
        ):
            raise ValidationError(f"invalid add_names spec: {spec!r}")
        declared.append((output, table, id_field, optional, field or "name"))
    if not declared:
        raise ValidationError(f"invalid add_names spec: {spec!r}")
    for output, table, id_field, optional, field in declared:
        if optional and entry[id_field] is None:
            entry[output] = None
        else:
            entry[output] = str(get_row(conn, table, int(entry[id_field]))[field])


def require_unique_code(conn: entries.Conn, table: str, code: str, label: str) -> None:
    """Refuse a code already present in ``table`` with the domain wording.

    The refusal is ``"<label> <code> already exists"`` exactly as the
    hand-written existence checks raised it; ``table`` must be a known
    table, never user input.
    """
    if table not in TABLES:
        raise ValidationError(f"unknown table: {table}")
    if conn.execute(f"SELECT id FROM {table} WHERE code = ?", (code,)).fetchone():
        raise RuleError(f"{label} {code} already exists")


def row_exists(conn: entries.Conn, table: str, **fields: Any) -> bool:
    """Whether a row matching every declared field exists in ``table``.

    The declared-field form of the hand-written
    ``SELECT id FROM t WHERE a = ? AND b = ?`` existence checks:
    columns are named beside their values, values stay bound, and a
    malformed declaration (unknown table, no fields, non-identifier
    column) refuses instead of building SQL.
    """
    if table not in TABLES:
        raise ValidationError(f"unknown table: {table}")
    if not fields:
        raise ValidationError(f"no fields declared for {table}")
    for column in fields:
        if not column.isidentifier():
            raise ValidationError(f"invalid column for {table}: {column}")
    where = " AND ".join(f"{column} = ?" for column in fields)
    row = conn.execute(f"SELECT id FROM {table} WHERE {where}", tuple(fields.values())).fetchone()
    return row is not None


def insert_created(conn: entries.Conn, table: str, **fields: Any) -> int:
    """Insert one row into a created-only table; return its id.

    For event/child tables that carry ``created_at`` and no
    ``updated_at``: the shared stamp is written here, exactly as the
    hand-written INSERT wrote ``now_iso()`` last. No audit entry.
    """
    names, bound = _declared_fields(table, "", (), fields)
    all_columns = [*names, "created_at"]
    placeholders = ", ".join("?" for _ in all_columns)
    cursor = conn.execute(
        f"INSERT INTO {table} ({', '.join(all_columns)}) VALUES ({placeholders})",
        (*bound, now_iso()),
    )
    return last_id(cursor)


def fetch_status(
    conn: entries.Conn, table: str, row_id: object, allowed: str, label: str, suffix: str = ""
) -> entries.Row:
    """Fetch a row, refusing statuses outside the declared ``a|b`` set.

    The refusal wording is the hand-written guard's exactly:
    ``"<label> <id> is <status><suffix>"``; a malformed allowed spec
    refuses instead of silently refusing every row.
    """
    statuses = allowed.split("|")
    if not allowed or any(not status.isidentifier() for status in statuses):
        raise ValidationError(f"invalid allowed statuses: {allowed!r}")
    row = get_row(conn, table, row_id)
    if str(row["status"]) not in statuses:
        raise StateError(f"{label} {row_id} is {row['status']}{suffix}")
    return row


def require_active(row: entries.Row, label: str, row_id: object, *, state: bool = False) -> None:
    """Refuse an inactive row with the domain wording and error kind."""
    if not row["active"]:
        error = StateError if state else RuleError
        raise error(f"{label} {row_id} is inactive")


def require_status(row: entries.Row, allowed: str, error: type[Exception], message: str) -> None:
    """Refuse a row whose status is outside the declared ``a|b`` set.

    A leading ``!`` declares the refused set instead; a malformed spec
    refuses instead of silently refusing every row.
    """
    refused = allowed.startswith("!")
    statuses = allowed[1:].split("|") if refused else allowed.split("|")
    if not statuses or any(not status.isidentifier() for status in statuses):
        raise ValidationError(f"invalid allowed statuses: {allowed!r}")
    if (str(row["status"]) in statuses) == refused:
        raise error(message)
