"""Shared mutation tails: audit a change, then return the row.

Almost every bespoke mutation ended with the same two lines -- an
``audit(...)`` call immediately followed by returning either the
stored row or the domain detail for it. These helpers are that tail
once; the audit entry, its detail text and the returned mapping are
exactly what the hand-written pair produced, in the same order.
"""

from collections.abc import Callable
from datetime import date
from typing import Any, cast

from .helpers import Conn, Record, audit, get_row, row_dict


def audit_row(
    conn: Conn, actor: str, action: str, table: str, row_id: object, detail: str = ""
) -> Record:
    """Audit a mutation, then return the stored row as a dict.

    ``row_id`` is object-typed like get_row's: callers pass the id
    they already fetched the row by, and get_row's checks below are
    the validation, exactly as the hand-written pair's fetch was.
    """
    audit(conn, actor, action, table, cast(int, row_id), detail)
    return row_dict(get_row(conn, table, row_id))


def audited(
    conn: Conn,
    actor: str,
    action: str,
    table: str,
    row_id: int,
    detail: Callable[..., Record],
    audit_detail: str = "",
    *,
    as_of: date | None = None,
    detail_id: int | None = None,
) -> Record:
    """Audit a mutation, then return the domain detail for the row.

    ``as_of`` forwards to detail functions that take a detail day,
    exactly as the hand-written ``return detail(conn, id, as_of=day)``
    pair did; omitted, the detail is called without it. ``detail_id``
    names the detail row when the audit entry is for a child row
    (a check or use) but the returned detail is its parent.
    """
    audit(conn, actor, action, table, row_id, audit_detail)
    target = row_id if detail_id is None else detail_id
    if as_of is not None:
        return detail(conn, target, as_of=as_of)
    return detail(conn, target)


def expire_sweep(
    conn: Conn,
    actor: str,
    table: str,
    where: str,
    day: date,
    action: str,
    audit_detail: str = "",
    *,
    order_by_id: bool = True,
    **fields: Any,
) -> list[int]:
    """Expire every row matching ``where`` (one ``?`` for the day).

    The expiry sweeps repeated one loop: select the lapsed ids,
    update each row's status and dated fields, audit each expiry.
    ``fields`` are the update values beside the caller's declared
    status; the returned ids are in selection order. Table and
    clause identifiers come only from module allowlists in the
    calling domain; the day is a bound parameter.
    """
    from .helpers import update_fields

    order = " ORDER BY id" if order_by_id else ""
    rows = conn.execute(
        f"SELECT id FROM {table} WHERE {where}{order}", (day.isoformat(),)
    ).fetchall()
    ids = [int(row["id"]) for row in rows]
    for row_id in ids:
        update_fields(conn, table, row_id, **fields)
        audit(conn, actor, action, table, row_id, audit_detail)
    return ids
