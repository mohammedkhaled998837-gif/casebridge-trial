"""Keep the purchase day and post each replacement once, on the desk day."""

from datetime import date

from . import helpers, validation
from .entries import Conn, Record
from .errors import RuleError, StateError
from .store import Store


def _latest(conn: Conn, table: str, row_id: int) -> Record:
    """Following the original id again replaces only the current amount."""
    seen: set[int] = set()
    while row_id not in seen:
        seen.add(row_id)
        child = conn.execute(f"SELECT id FROM {table} WHERE corrects_id = ?", (row_id,)).fetchone()
        if child is None:
            return helpers.fetch_dict(conn, table, row_id)
        row_id = int(child[0])
    raise StateError("circular correction history, check the import")


def manual_link(
    conn: Conn,
    parent_id: int,
    day: date,
    category: str,
    description: str,
    *,
    kind: str = "",
    receipt_ref: str = "",
) -> int | None:
    """Link an exact repeat of a single fresh void. Never guess between candidates."""
    if day >= validation.today():
        return None
    if kind:
        table, parent, purchase = "petty_transactions", "float_id", "occurred_on"
        command = "petty-transaction-correct"
    else:
        table, parent, purchase = "grant_expenses", "grant_id", "spent_on"
        command = "grant-expense-correct"
    candidates = conn.execute(
        f"SELECT * FROM {table} WHERE {parent} = ? AND {purchase} = ? AND voided_on > ?",
        (parent_id, day.isoformat(), day.isoformat()),
    )
    matches = [
        r
        for r in candidates
        if (not kind or r["kind"] == kind)
        and (
            validation.identity_key(r["description"]) == validation.identity_key(description)
            or (receipt_ref and r["receipt_ref"] == receipt_ref)
        )
    ]
    if not matches:
        return None
    old = matches[0]
    if (
        len(matches) != 1
        or old["category"] != category
        or old["description"] != description
        or old["voided_on"] != validation.today().isoformat()
        or _latest(conn, table, old["id"])["id"] != old["id"]
    ):
        raise RuleError(
            f"possible repeat of a voided entry. Use {command} {old['id']} "
            "--amount-cents AMOUNT --reason REASON"
        )
    return int(old["id"])


def correct_expense(
    store: Store, actor: str, expense_id: int, *, amount_cents: int, reason: str
) -> Record:
    """Retain grant, category, approval and purchase day. Recheck both budgets."""
    from .funding import _post_expense, void_expense

    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    amount = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10**12)
    with store.write() as conn:
        old = _latest(conn, "grant_expenses", expense_id)
        if not old["voided"]:
            void_expense(store, actor, old["id"], reason=reason, voided_on=validation.today())
        return _post_expense(
            conn,
            actor,
            old["grant_id"],
            old["category"],
            amount,
            helpers.row_date(old, "spent_on"),
            old["description"],
            old["approved_by"],
            old["id"],
        )


def correct_transaction(
    store: Store, actor: str, transaction_id: int, *, amount_cents: int, reason: str
) -> Record:
    """Check the net effect, even when removing a top-up alone would overdraw."""
    from .petty_cash import _check_timeline, float_detail

    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason")
    amount = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10_000_000)
    day = validation.today()
    with store.write() as conn:
        old = _latest(conn, "petty_transactions", transaction_id)
        float_id = int(old["float_id"])
        petty = helpers.get_row(conn, "petty_floats", float_id)
        if petty["status"] != "active":
            raise StateError(f"float {float_id} is closed. Use petty-float-list to check it")
        delta = amount
        if old["status"] == "recorded":
            delta -= int(old["amount_cents"])
        _check_timeline(
            conn,
            float_id,
            day,
            -delta if old["kind"] == "spend" else delta,
            int(petty["limit_cents"]),
        )
        if old["status"] == "recorded":
            helpers.update_fields(
                conn,
                "petty_transactions",
                old["id"],
                status="void",
                void_reason=reason,
                voided_on=day,
            )
        new_id = helpers.insert_fields(
            conn,
            "petty_transactions",
            amount_cents=amount,
            posted_on=day,
            corrects_id=old["id"],
            **{
                k: old[k]
                for k in (
                    "float_id",
                    "kind",
                    "category",
                    "occurred_on",
                    "staff_id",
                    "description",
                    "receipt_ref",
                    "note",
                )
            },
        )
        helpers.audit(
            conn,
            actor,
            "petty.transaction_correct",
            "petty_transactions",
            new_id,
            f"{old['id']}:{amount}",
        )
        return float_detail(conn, float_id)
