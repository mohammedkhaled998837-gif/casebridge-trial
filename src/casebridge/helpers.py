"""Shared service-layer helpers: actor, audit, row access."""

import os
import re
from collections.abc import Collection, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

from .entries import (
    Conn as Conn,
    Counts as Counts,
    OptRecord as OptRecord,
    OptText as OptText,
    Record as Record,
    Row as Row,
    StrList as StrList,
    before_day as before_day,
    count as count,
    days_since as days_since,
    derive_due as derive_due,
    field_sum as field_sum,
    field_totals as field_totals,
    flag_totals as flag_totals,
    flagged as flagged,
    group_entries as group_entries,
    iso_or_none as iso_or_none,
    latest_fields as latest_fields,
    latest_flags as latest_flags,
    lengths as lengths,
    matching as matching,
    or_stored as or_stored,
    project as project,
    project_all as project_all,
    report_dict as report_dict,
    row_bool as row_bool,
    row_int as row_int,
    row_text as row_text,
    select as select,
    status_count as status_count,
    total as total,
)
from .errors import StateError, ValidationError
from .helpers_tables import TABLES
from .prologues import (
    actor_choice as actor_choice,
    actor_choice_note as actor_choice_note,
    actor_code as actor_code,
    actor_date as actor_date,
    actor_day as actor_day,
    actor_day_note as actor_day_note,
    actor_int as actor_int,
    actor_note as actor_note,
    actor_text as actor_text,
    actor_upper as actor_upper,
    choice_date as choice_date,
    choice_day_inputs as choice_day_inputs,
    choice_int as choice_int,
    choice_note as choice_note,
    choice_pair as choice_pair,
    choice_text as choice_text,
    date_note as date_note,
    date_pair as date_pair,
    day_note as day_note,
    int_choice as int_choice,
    int_note as int_note,
    int_pair as int_pair,
    note_int as note_int,
    optional_pair as optional_pair,
    require_actor as require_actor,
    text_choice as text_choice,
    text_int as text_int,
    transition_inputs as transition_inputs,
)
from .row_writes import (
    _NAME_EXCEPTIONS as _NAME_EXCEPTIONS,
    _check_columns as _check_columns,
    _singular_name as _singular_name,
    add_names as add_names,
    audit as audit,
    fetch_dict as fetch_dict,
    fetch_status as fetch_status,
    get_row as get_row,
    insert_audited as insert_audited,
    insert_created as insert_created,
    insert_fields as insert_fields,
    insert_row as insert_row,
    keep_empty as keep_empty,
    keep_none as keep_none,
    keep_unless as keep_unless,
    last_id as last_id,
    now_iso as now_iso,
    parent_fields as parent_fields,
    require_active as require_active,
    require_status as require_status,
    require_unique_code as require_unique_code,
    row_dict as row_dict,
    row_exists as row_exists,
    row_name as row_name,
    update_audited as update_audited,
    update_fields as update_fields,
    update_row as update_row,
)
from .store import Store
from .validation import parse_date, require_order as require_order


def open_private_file(path: str | Path, *, exclusive: bool = False) -> int:
    """Open a file owner-only from the first byte; return its fd.

    The one opener for every private export/backup/report file.
    ``os.fchmod`` does not exist on Windows Python before 3.13, so it
    is used only when present: where it exists a pre-existing loose
    file is tightened to 0600 too, and where it does not the file is
    still created and written instead of crashing the command.
    """
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC)
    fd = os.open(path, flags, 0o600)
    fchmod = getattr(os, "fchmod", None)
    if fchmod is not None:
        try:
            fchmod(fd, 0o600)
        except BaseException:
            os.close(fd)
            raise
    return fd


def detail_row(
    conn: Conn, table: str, row_id: object, as_of: date | None = None
) -> tuple[Record, date]:
    """Fetch one row as a dict with the detail day (today when omitted).

    The shared prologue of the bespoke ``*_detail`` functions; lookup
    errors are exactly ``get_row``'s.
    """
    return row_dict(get_row(conn, table, row_id)), as_of or date.today()


def rows_dict(rows: list[Row]) -> list[Record]:
    return [dict(r) for r in rows]


def row_date(entry: Mapping[str, Any] | Row, field: str) -> date:
    """Parse a stored ISO date field from a row dict."""
    return date.fromisoformat(str(entry[field]))


def present_payment_as_of(item: Record, day: date, undecided_status: str = "submitted") -> None:
    """Present a payment row as it stood on ``day``.

    A payment reversed after the as-of day was still paid on that
    day, so an approved row whose payment day has passed and whose
    reversal day has not reads as paid. The other way round, a
    payment (or a decision) dated after the as-of day had not
    happened yet on that day: an April payment must not make the
    March report read paid, so the row reads approved-unpaid then,
    and undecided when the decision itself is still to come. A
    decision reversed after the as-of day still stood on that
    day, so the row reads with the reversed decision then; the
    reversal is its own dated movement, not an erasure.
    """
    reversal_after = bool(
        item.get("decision_reversed_on") and row_date(item, "decision_reversed_on") > day
    )
    decision_stood = (
        reversal_after
        and bool(item.get("reversed_decision"))
        and (
            (
                item["status"] == undecided_status
                and item.get("decided_on")
                and row_date(item, "decided_on") <= day
            )
            or (
                item["status"] in ("approved", "rejected", "paid", "recovered")
                and item.get("decided_on")
                and row_date(item, "decided_on") > day
            )
        )
    )
    if (
        item["status"] == "approved"
        and item.get("paid_on")
        and item.get("payment_reversed_on")
        and row_date(item, "paid_on") <= day < row_date(item, "payment_reversed_on")
    ):
        item["status"] = "paid"
    if item.get("payment_reversed_on") and row_date(item, "payment_reversed_on") > day:
        item["payment_reversed_on"] = None
    if item.get("paid_on") and row_date(item, "paid_on") > day:
        item["paid_on"] = None
        if item["status"] in ("paid", "recovered"):
            item["status"] = "approved"
    if item.get("decided_on") and row_date(item, "decided_on") > day:
        item["decided_on"] = None
        if item["status"] in ("approved", "rejected", "paid", "recovered"):
            item["status"] = undecided_status
    if decision_stood:
        item["status"] = item["reversed_decision"]
    if reversal_after:
        item["decision_reversed_on"] = None
        item["reversed_decision"] = None
    elif item.get("decision_reversed_on") and item["status"] == undecided_status:
        # The reversal had happened by this day and no new decision
        # stands, so the reversed decision no longer presents.
        item["decided_on"] = None
        for approver in ("approved_by_staff_id", "decided_by_staff_id"):
            if approver in item:
                item[approver] = None


def _check_tail(tail: str) -> None:
    """Declared-literal guard: known tables only, no nested statements.

    Tails are code literals, never user input; this keeps a future
    caller from widening one into a subquery, set operation, comment
    trick or a join against an internal table.
    """
    words = tail.split()
    upper = [word.upper().strip("(),") for word in words]
    head = tail
    for keyword in (" WHERE ", " GROUP ", " ORDER ", " LIMIT "):
        head = head.split(keyword)[0]
    if (
        not words
        or words[0] not in TABLES
        or "," in head
        or ";" in tail
        or "--" in tail
        or "/*" in tail
        or {"SELECT", "UNION", "EXCEPT", "INTERSECT"} & set(upper)
        or any(
            upper[i] == "JOIN" and (i + 1 >= len(words) or words[i + 1] not in TABLES)
            for i in range(len(words))
        )
    ):
        raise ValidationError(f"unknown aggregate tail: {tail!r}")


def row_count(conn: Conn, tail: str, params: tuple[Any, ...] = ()) -> int:
    """Count rows for a declared ``FROM`` tail, e.g. ``"matters WHERE ..."``.

    The tail is a code literal whose first word must be a known table;
    values are always bound through ``params``, never interpolated.
    """
    _check_tail(tail)
    row = conn.execute(f"SELECT COUNT(*) FROM {tail}", params).fetchone()
    return int(row[0])


def sum_rows(conn: Conn, column: str, tail: str, params: tuple[Any, ...] = ()) -> int:
    """Sum one integer column over a declared ``FROM`` tail; empty is 0."""
    if not column.isidentifier():
        raise ValidationError(f"invalid sum column: {column!r}")
    _check_tail(tail)
    row = conn.execute(f"SELECT COALESCE(SUM({column}), 0) FROM {tail}", params).fetchone()
    return int(row[0])


def group_counts(
    conn: Conn,
    column: str,
    tail: str,
    params: tuple[Any, ...] = (),
    *,
    defaults: tuple[str, ...] = (),
) -> dict[str, int]:
    """Count rows grouped by one column over a declared ``FROM`` tail.

    ``defaults`` keys start at 0 in declared order; grouped values not
    in ``defaults`` are appended in query order, exactly as assigning
    into a seeded dict did.
    """
    if not column.isidentifier():
        raise ValidationError(f"invalid group column: {column!r}")
    _check_tail(tail)
    counts = {key: 0 for key in defaults}
    rows = conn.execute(
        f"SELECT {column}, COUNT(*) AS n FROM {tail} GROUP BY {column}", params
    ).fetchall()
    for row in rows:
        counts[str(row[column])] = int(row["n"])
    return counts


def select_rows(conn: Conn, tail: str, params: tuple[Any, ...] = ()) -> list[Record]:
    """All columns for a declared ``FROM`` tail, e.g. ``"matters WHERE ..."``.

    Same declared-literal guard as :func:`row_count`: known tables only,
    values always bound through ``params``, never interpolated.
    """
    _check_tail(tail)
    return rows_dict(conn.execute(f"SELECT * FROM {tail}", params).fetchall())


_ORDER_TERM = re.compile(
    r"^(?:[a-z_][a-z0-9_]*|COALESCE\([a-z_][a-z0-9_]*, '[^']+'\))(?: (?:ASC|DESC))?$"
)


def child_rows(conn: Conn, spec: str, parent_id: object) -> list[Record]:
    """Child rows for a declared ``"table|parent_field|order"`` spec.

    The detail-view child list every domain wrote by hand -- one
    parent equality plus a declared ordering -- declared once; the
    table must be known, the field an identifier and every order
    term a plain column (optionally COALESCE-wrapped) with an
    optional direction, refused otherwise. The parent value is
    bound, never interpolated, exactly as the hand-written
    ``select_rows`` tail bound it.
    """
    parts = spec.split("|")
    if len(parts) != 3:
        raise ValidationError(f"bad child-rows spec: {spec!r}")
    table, field, order = parts
    terms = [term.strip() for term in re.split(r",(?![^()]*\))", order)]
    if (
        table not in TABLES
        or not field.isidentifier()
        or not terms
        or any(not _ORDER_TERM.match(term) for term in terms)
    ):
        raise ValidationError(f"bad child-rows spec: {spec!r}")
    return select_rows(conn, f"{table} WHERE {field} = ? ORDER BY {order}", (parent_id,))


def child_count(conn: Conn, spec: str, parent_id: object) -> int:
    """Count child rows for a declared ``"table|parent_field"`` spec.

    The detail-view child count every domain wrote by hand, declared
    once with the same strict table/field refusal as
    :func:`child_rows`; the parent value is bound, never
    interpolated, exactly as the hand-written ``row_count`` tail
    bound it.
    """
    parts = spec.split("|")
    if len(parts) != 2 or parts[0] not in TABLES or not parts[1].isidentifier():
        raise ValidationError(f"bad child-count spec: {spec!r}")
    table, field = parts
    return row_count(conn, f"{table} WHERE {field} = ?", (parent_id,))


def query_dicts(conn: Conn, sql: str, params: tuple[Any, ...] = ()) -> list[Record]:
    """Run a declared query and return its rows as dicts, in order.

    ``sql`` is a code literal at the call site (bespoke columns or
    joins the declared-tail helpers cannot express); values are always
    bound through ``params``, never interpolated.
    """
    return rows_dict(conn.execute(sql, params).fetchall())


def first_row(conn: Conn, sql: str, params: tuple[Any, ...] = ()) -> Row | None:
    """First row of a declared query, or None when nothing matches.

    Same declared-literal rule as :func:`query_dicts`: ``sql`` is a
    code literal and values are bound through ``params``.
    """
    return cast("Row | None", conn.execute(sql, params).fetchone())


def overlapping_rows(
    rows: Collection[Row],
    starts: datetime,
    ends: datetime,
    start_column: str = "starts_at",
    end_column: str = "ends_at",
) -> list[Row]:
    """Rows whose stored window overlaps [starts, ends) as instants.

    Stored timestamps carry the offset they were entered with, so
    comparing ISO text misses a real overlap written in another
    offset (a remote interpreter, the DST fall-back day) and invents
    clashes that are not there. Parse and compare aware datetimes.
    """
    return [
        row
        for row in rows
        if datetime.fromisoformat(str(row[start_column])) < ends
        and starts < datetime.fromisoformat(str(row[end_column]))
    ]


def must_row(conn: Conn, sql: str, params: tuple[Any, ...] = ()) -> Row:
    """First row of a declared query that always returns one.

    For aggregates and upsert read-backs, where a missing row is a
    programming error rather than a domain outcome; refuses with
    ``LookupError`` instead of letting ``None`` be indexed.
    """
    row = first_row(conn, sql, params)
    if row is None:
        raise LookupError(f"declared query returned no row: {sql!r}")
    return row


def transitions(spec: str) -> dict[str, frozenset[str]]:
    """Parse a declared transition map: ``"draft>active,retired;active>retired;retired>"``.

    Each ``;`` clause is ``current>target,target``; an empty target list
    is a terminal state. Malformed clauses, duplicate states and
    duplicate targets refuse at import time instead of silently
    widening or narrowing what a domain allows.
    """
    allowed: dict[str, frozenset[str]] = {}
    for clause in spec.split(";"):
        current, sep, targets = clause.partition(">")
        names = targets.split(",") if targets else []
        if (
            not sep
            or not current.isidentifier()
            or current in allowed
            or any(not name.isidentifier() for name in names)
            or len(set(names)) != len(names)
        ):
            raise ValidationError(f"invalid transitions spec: {spec!r}")
        allowed[current] = frozenset(names)
    if not allowed:
        raise ValidationError(f"invalid transitions spec: {spec!r}")
    return allowed


def check_transition(
    current: object, allowed: Mapping[str, Collection[str]], target: str, label: str
) -> None:
    """Refuse a status move the declared map does not allow.

    The message is the long-standing domain wording, with ``label``
    carrying any id the caller used to interpolate.
    """
    if target not in allowed[str(current)]:
        raise StateError(f"{label} cannot move {current} -> {target}")


def list_audit(
    store: Store,
    *,
    entity: str | None = None,
    limit: int = 100,
    actor: str | None = None,
    action: str | None = None,
    since: object = None,
    until: object = None,
    timezone_name: str = "",
) -> list[Record]:
    """Audit rows newest first, searchable by entity/actor/action/date.

    created_at stays UTC in storage; created_at_local converts to the
    clinic timezone when one is named.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValidationError("limit must be between 1 and 1000")
    clauses: list[str] = []
    params: list[object] = []
    for column, value in (("entity", entity), ("actor", actor), ("action", action)):
        if value:
            clauses.append(f"{column} = ?")
            params.append(value)
    if since is not None:
        clauses.append("date(created_at) >= ?")
        params.append(parse_date(since, "since").isoformat())
    if until is not None:
        clauses.append("date(created_at) <= ?")
        params.append(parse_date(until, "until").isoformat())
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = store.conn.execute(
        f"SELECT * FROM audit_log{where} ORDER BY id DESC LIMIT ?", (*params, limit)
    ).fetchall()
    result = rows_dict(rows)
    if timezone_name:
        from datetime import datetime
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValidationError(f"timezone must be an IANA name, not {timezone_name!r}") from None
        for row in result:
            stamp = datetime.fromisoformat(str(row["created_at"]))
            row["created_at_local"] = stamp.astimezone(zone).isoformat()
            row["timezone"] = timezone_name
    return result


def verify_audit_chain(store: Store) -> Record:
    """Recompute the audit hash chain; tampering breaks it by id.

    Legacy pre-v42 rows (empty hash) are counted, not trusted: the
    chain starts at the first hashed row.
    """
    import hashlib

    rows = store.conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    prev = "GENESIS"
    checked = legacy = 0
    for row in rows:
        entry = dict(row)
        if not entry.get("entry_hash"):
            legacy += 1
            continue
        expected = hashlib.sha256(
            "|".join(
                (
                    prev,
                    str(entry["actor"]),
                    str(entry["action"]),
                    str(entry["entity"]),
                    str(entry["entity_id"]),
                    str(entry["detail"]),
                    str(entry["created_at"]),
                )
            ).encode()
        ).hexdigest()
        checked += 1
        if entry.get("prev_hash") != prev or entry["entry_hash"] != expected:
            return {"ok": False, "checked": checked, "legacy": legacy, "broken_id": entry["id"]}
        prev = entry["entry_hash"]
    return {"ok": True, "checked": checked, "legacy": legacy, "broken_id": None}


def check_ref(conn: Conn, table: str, row_id: object) -> None:
    """Validate an optional foreign key: absent is fine, present must exist.

    Lookup errors are exactly ``get_row``'s, so a dangling optional
    reference refuses with the same message as a required one.
    """
    if row_id is not None:
        get_row(conn, table, row_id)


def active_staff(conn: Conn, staff_id: object, role: str = "") -> Row:
    """Fetch a staff row and refuse inactive staff for new work.

    ``role`` names the assignment in the refusal, preserving the
    wording domains used before this helper existed.
    """
    from .errors import RuleError

    staff = get_row(conn, "staff", staff_id)
    if not staff["active"]:
        if role:
            raise RuleError(f"{role} is not an active staff member")
        raise RuleError(f"staff {staff_id} is inactive")
    return staff
