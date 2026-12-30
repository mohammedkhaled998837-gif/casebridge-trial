"""Grant budget lines, virement and spent-total helper."""

from typing import Any

from . import helpers, validation
from .entries import Conn, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store


def _spent_cents(conn: Conn, grant_id: int, category: OptText = None, as_of: OptText = None) -> int:
    sql = (
        "SELECT COALESCE(SUM(amount_cents), 0) FROM grant_expenses"
        " WHERE grant_id = ? AND voided = 0"
    )
    params: list[Any] = [grant_id]
    if category is not None:
        sql += " AND category = ?"
        params.append(category)
    if as_of is not None:
        # A period report counts only what had happened by its day.
        sql += " AND spent_on <= ?"
        params.append(as_of)
    return int(conn.execute(sql, params).fetchone()[0])


def set_budget_line(
    store: Store, actor: str, grant_id: int, *, category: str, allocated_cents: int
) -> Record:
    """Create or resize a category allocation; never over-allocate."""
    actor = helpers.require_actor(actor)
    category = validation.require_text(category, "category", max_len=60)
    if category != category.lower() or " " in category:
        raise ValidationError(
            "category must be a lowercase clinic category name like staffing or legal_fees"
        )
    allocated_cents = validation.require_int(
        allocated_cents, "allocated_cents", minimum=0, maximum=10**12
    )
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] in ("closed", "rejected"):
            raise StateError(f"grant {grant_id} is {grant['status']}; budget is frozen")
        spent = _spent_cents(conn, grant_id, category)
        if allocated_cents < spent:
            raise RuleError(
                f"category {category} already spent {spent} cents;"
                f" allocation cannot drop to {allocated_cents}"
            )
        others = helpers.sum_rows(
            conn,
            "allocated_cents",
            "grant_budgets WHERE grant_id = ? AND category != ?",
            (grant_id, category),
        )
        if others + allocated_cents > int(grant["amount_cents"]):
            raise RuleError(
                f"budget lines would total {others + allocated_cents} cents,"
                f" above the grant amount {grant['amount_cents']}"
            )
        conn.execute(
            "INSERT INTO grant_budgets (grant_id, category, allocated_cents, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (grant_id, category) DO UPDATE SET"
            " allocated_cents = excluded.allocated_cents, updated_at = excluded.updated_at",
            (grant_id, category, allocated_cents, helpers.now_iso(), helpers.now_iso()),
        )
        helpers.audit(conn, actor, "grant.budget", "grants", grant_id, category)
        from .funding import grant_detail

        return grant_detail(conn, grant_id)


def vire_budget(
    store: Store,
    actor: str,
    grant_id: int,
    *,
    from_category: str,
    to_category: str,
    amount_cents: int,
    reason: str,
) -> Record:
    """Move allocation between budget categories (a virement).

    The grant total is unchanged. The source line cannot drop below
    what it already spent, and the move is audit-logged with its
    reason because funders often require virements to be explained.
    """
    actor, from_category = helpers.actor_choice(
        actor, from_category, "from_category", validation.BUDGET_CATEGORIES
    )
    to_category = validation.require_choice(
        to_category, "to_category", validation.BUDGET_CATEGORIES
    )
    if from_category == to_category:
        raise ValidationError("from_category and to_category must differ")
    amount_cents = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10**12)
    reason = validation.require_text(reason, "reason", max_len=1000)
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] in ("closed", "rejected"):
            raise StateError(f"grant {grant_id} is {grant['status']}; budget is frozen")
        source = conn.execute(
            "SELECT allocated_cents FROM grant_budgets WHERE grant_id = ? AND category = ?",
            (grant_id, from_category),
        ).fetchone()
        if source is None:
            raise RuleError(f"grant {grant_id} has no {from_category} budget line")
        source_allocated = int(source["allocated_cents"])
        source_spent = _spent_cents(conn, grant_id, from_category)
        if source_allocated - amount_cents < source_spent:
            raise RuleError(
                f"{from_category} has {source_allocated - source_spent} unspent cents;"
                f" cannot vire {amount_cents}"
            )
        conn.execute(
            "UPDATE grant_budgets SET allocated_cents = allocated_cents - ?,"
            " updated_at = ? WHERE grant_id = ? AND category = ?",
            (amount_cents, helpers.now_iso(), grant_id, from_category),
        )
        conn.execute(
            "INSERT INTO grant_budgets (grant_id, category, allocated_cents, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (grant_id, category) DO UPDATE SET"
            " allocated_cents = allocated_cents + excluded.allocated_cents,"
            " updated_at = excluded.updated_at",
            (grant_id, to_category, amount_cents, helpers.now_iso(), helpers.now_iso()),
        )
        helpers.audit(
            conn,
            actor,
            "grant.virement",
            "grants",
            grant_id,
            f"{from_category}->{to_category} {amount_cents}: {reason}",
        )
        from .funding import grant_detail

        return grant_detail(conn, grant_id)
