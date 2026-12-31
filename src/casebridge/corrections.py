"""Keep the purchase day and post each replacement once, on the desk day."""

from datetime import date

from . import helpers, validation
from .entries import Conn, Record, Row
from .errors import RuleError, StateError, ValidationError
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
    answer: tuple[int | None, bool] = (None, False),
    *,
    kind: str = "",
    receipt_ref: str = "",
) -> int | None:
    """Find the voided entry that a new entry replaces.

    An exact repeat of a single void of today links by itself. Any other
    back-dated entry that may be a voided one typed again is refused until
    the clerk answers: it replaces that entry, or it is a separate purchase.
    Guessing wrong would count one purchase twice in a closed month.
    """
    replaces, separate = answer
    if kind:
        table, parent, purchase = "petty_transactions", "float_id", "occurred_on"
        command = "petty-transaction-correct"
    else:
        table, parent, purchase = "grant_expenses", "grant_id", "spent_on"
        command = "grant-expense-correct"
    if replaces is not None and separate:
        raise ValidationError("an entry replaces another one or is separate, not both")
    if replaces is None and (separate or day >= validation.today()):
        return None
    voided = [
        row
        for row in conn.execute(
            f"SELECT * FROM {table} WHERE {parent} = ? AND voided_on IS NOT NULL ORDER BY id",
            (parent_id,),
        )
        if not kind or row["kind"] == kind
    ]
    waiting = {row["id"] for row in voided if _latest(conn, table, row["id"])["id"] == row["id"]}
    if replaces is not None:
        if replaces not in waiting:
            raise RuleError(
                f"entry {replaces} is not a voided entry here that waits for a replacement."
                f" Use {command} {replaces} to change an entry"
            )
        return replaces

    def same_words(row: Row) -> bool:
        words = validation.identity_key(row["description"]) == validation.identity_key(description)
        return words or bool(receipt_ref and row["receipt_ref"] == receipt_ref)

    fresh = [row for row in voided if row["voided_on"] > day.isoformat()]
    repeats = [r for r in fresh if r[purchase] == day.isoformat() and same_words(r)]
    if len(repeats) == 1:
        old = repeats[0]
        if (
            old["id"] in waiting
            and old["category"] == category
            and old["description"] == description
            and old["voided_on"] == validation.today().isoformat()
        ):
            return int(old["id"])
    asked = [
        str(r["id"])
        for r in fresh
        if r["id"] in waiting and (r[purchase] == day.isoformat() or same_words(r))
    ]
    if asked:
        raise RuleError(
            f"this may be voided entry {' or '.join(asked)} typed again. If it replaces it,"
            f" give that number as replaces (--replaces {asked[0]})."
            " If it is another purchase, mark it as separate (--separate)"
        )
    if repeats:
        raise RuleError(
            f"possible repeat of entry {repeats[0]['id']}, which was corrected. Use {command}"
            f" {repeats[0]['id']} --amount-cents AMOUNT --reason REASON."
            " If it is another purchase, mark it as separate (--separate)"
        )
    return None


def _require_change(*values: object) -> None:
    if all(value is None for value in values):
        raise ValidationError("give the right amount_cents, category or description")


def correct_expense(
    store: Store,
    actor: str,
    expense_id: int,
    *,
    amount_cents: int | None = None,
    category: str | None = None,
    description: str | None = None,
    reason: str,
) -> Record:
    """Keep what is not given, the approval and the purchase day. Recheck both budgets."""
    from .funding import _post_expense, void_expense
    from .grant_budgets import budget_category

    _require_change(amount_cents, category, description)
    if category is not None:
        category = budget_category(category)
    if description is not None:
        description = validation.require_text(description, "description", max_len=500)

    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        old = _latest(conn, "grant_expenses", expense_id)
        amount = validation.require_int(
            old["amount_cents"] if amount_cents is None else amount_cents,
            "amount_cents",
            minimum=1,
            maximum=10**12,
        )
        if not old["voided"]:
            void_expense(store, actor, old["id"], reason=reason, voided_on=validation.today())
        return _post_expense(
            conn,
            actor,
            old["grant_id"],
            category or old["category"],
            amount,
            helpers.row_date(old, "spent_on"),
            description or old["description"],
            old["approved_by"],
            old["id"],
        )


def correct_transaction(
    store: Store,
    actor: str,
    transaction_id: int,
    *,
    amount_cents: int | None = None,
    category: str | None = None,
    description: str | None = None,
    reason: str,
) -> Record:
    """Check the net effect, even when removing a top-up alone would overdraw."""
    from .petty_cash import CATEGORIES, _check_timeline, float_detail

    _require_change(amount_cents, category, description)
    if category is not None:
        category = validation.require_choice(category, "category", CATEGORIES)
    if description is not None:
        description = validation.require_text(description, "description", max_len=1000)
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason")
    day = validation.today()
    with store.write() as conn:
        old = _latest(conn, "petty_transactions", transaction_id)
        amount = validation.require_int(
            old["amount_cents"] if amount_cents is None else amount_cents,
            "amount_cents",
            minimum=1,
            maximum=10_000_000,
        )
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
            category=category or old["category"],
            description=description or old["description"],
            **{
                k: old[k]
                for k in ("float_id", "kind", "occurred_on", "staff_id", "receipt_ref", "note")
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
