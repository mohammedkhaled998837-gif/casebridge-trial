"""Grant payment instalments: scheduled vs received funder cash."""

from . import helpers, listing, validation
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

# --- payment instalments ----------------------------------------------


def _reference_recorded(
    conn: Conn, reference: str, *, received_only: bool = False, exclude_id: int | None = None
) -> bool:
    """Whether this bank reference is already on a payment row.

    Compared with ``validation.identity_key`` in Python because SQLite
    ``lower()`` folds ASCII only and would let one payment count twice
    when its reference is copied with a non-ASCII letter's case changed.
    """
    key = validation.identity_key(reference)
    rows = conn.execute(
        "SELECT id, reference FROM grant_payments WHERE reference != ''"
        + (" AND received_on IS NOT NULL" if received_only else "")
    ).fetchall()
    return any(
        row["id"] != exclude_id and validation.identity_key(row["reference"]) == key for row in rows
    )


def schedule_payment(
    store: Store,
    actor: str,
    grant_id: int,
    *,
    amount_cents: int,
    due_on: object,
    reference: str = "",
    note: str = "",
) -> Record:
    """Schedule a funder instalment; scheduled total may not exceed
    the grant amount, so a typo cannot promise money twice."""
    actor, amount_cents = helpers.actor_int(actor, amount_cents, "amount_cents", 1, 10**12)
    due = validation.parse_date(due_on, "due_on")
    reference = validation.optional_text(reference, "reference", max_len=200)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] not in ("awarded", "active"):
            raise StateError(
                f"grant {grant_id} is {grant['status']}; instalments need an awarded grant"
            )
        if reference and _reference_recorded(conn, reference):
            raise RuleError(
                f"payment reference {reference} already recorded; "
                "one bank payment cannot count twice"
            )
        scheduled = helpers.sum_rows(
            conn, "amount_cents", "grant_payments WHERE grant_id = ?", (grant_id,)
        )
        if scheduled + amount_cents > helpers.row_int(grant, "amount_cents"):
            raise RuleError(
                f"instalments would total {scheduled + amount_cents} cents,"
                f" above the grant amount {grant['amount_cents']}"
            )
        payment_id = helpers.insert_fields(
            conn,
            "grant_payments",
            "grant_id amount_cents due_on reference note",
            (grant_id, amount_cents, due, reference, note),
        )
        helpers.audit(conn, actor, "grant.payment_schedule", "grants", grant_id, due.isoformat())
        return helpers.fetch_dict(conn, "grant_payments", payment_id)


def receive_payment(
    store: Store, actor: str, payment_id: int, *, received_on: object, reference: str = ""
) -> Record:
    actor, received = helpers.actor_date(actor, received_on, "received_on")
    reference = validation.optional_text(reference, "reference", max_len=200)
    with store.write() as conn:
        payment = helpers.get_row(conn, "grant_payments", payment_id)
        if payment["received_on"]:
            raise StateError(f"payment {payment_id} was already received")
        grant = helpers.get_row(conn, "grants", helpers.row_int(payment, "grant_id"))
        if grant["status"] not in ("awarded", "active", "closed"):
            raise StateError(f"grant is {grant['status']}; payments need an awarded grant")
        from datetime import date as _date

        if received > _date.today():
            raise ValidationError(
                "received_on is in the future; record receipt when the money arrives"
            )
        effective_ref = reference or payment["reference"]
        if effective_ref and _reference_recorded(
            conn, effective_ref, received_only=True, exclude_id=payment_id
        ):
            raise RuleError(
                f"payment reference {effective_ref} already received; "
                "one bank payment cannot count twice"
            )
        conn.execute(
            "UPDATE grant_payments SET received_on = ?,"
            " reference = CASE WHEN ? != '' THEN ? ELSE reference END,"
            " updated_at = ? WHERE id = ?",
            (received.isoformat(), reference, reference, helpers.now_iso(), payment_id),
        )
        helpers.audit(
            conn,
            actor,
            "grant.payment_receive",
            "grants",
            helpers.row_int(payment, "grant_id"),
            received.isoformat(),
        )
        return helpers.fetch_dict(conn, "grant_payments", payment_id)


def list_payments(store: Store, grant_id: int, *, as_of: object = None) -> list[Record]:
    rows = listing.row_list(
        store,
        "grant_payments|due_on, id",
        "*",
        (("day", as_of), ("parent", "grant_id", grant_id, "grants")),
    )
    day = validation.as_of_day(as_of)
    for row in rows:
        # A receipt dated after the as-of day had not happened yet on
        # that day, so the instalment still reads unreceived then.
        if row["received_on"] and helpers.row_date(row, "received_on") > day:
            row["received_on"] = None
        row.update(
            overdue=bool(not row["received_on"] and helpers.row_date(row, "due_on") < day),
            days_until_due=(helpers.row_date(row, "due_on") - day).days,
        )
    return rows
