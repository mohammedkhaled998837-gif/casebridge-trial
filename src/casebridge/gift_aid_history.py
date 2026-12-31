"""Dated Gift Aid payments, released donations and amounts returned."""

from datetime import date

from . import helpers, validation
from .entries import Conn, Record
from .errors import RuleError
from .store import Store


def movement(
    conn: Conn, claim_id: int, kind: str, amount: int, day: date, donation_id: int | None = None
) -> None:
    helpers.insert_created(
        conn,
        "gift_aid_movements",
        claim_id=claim_id,
        kind=kind,
        donation_id=donation_id,
        amount_cents=amount,
        moved_on=day,
    )


def release(conn: Conn, claim_id: int) -> None:
    """Free the unique donation link, retaining its membership on earlier days."""
    conn.execute(
        "INSERT INTO gift_aid_movements "
        "(claim_id, donation_id, kind, amount_cents, moved_on, created_at) "
        "SELECT claim_id, donation_id, 'released', amount_cents, ?, ? "
        "FROM gift_aid_claim_items WHERE claim_id = ?",
        (validation.today().isoformat(), helpers.now_iso(), claim_id),
    )
    conn.execute("DELETE FROM gift_aid_claim_items WHERE claim_id = ?", (claim_id,))


def on_refund(conn: Conn, donation_id: int, day: date) -> Record:
    item = conn.execute(
        "SELECT i.*, c.status, c.reference FROM gift_aid_claim_items i "
        "JOIN gift_aid_claims c ON i.claim_id = c.id WHERE i.donation_id = ?",
        (donation_id,),
    ).fetchone()
    if item is None:
        return {}
    claim_id = int(item["claim_id"])
    draft = item["status"] == "draft"
    if draft:
        movement(conn, claim_id, "removed", item["amount_cents"], day, donation_id)
        conn.execute("DELETE FROM gift_aid_claim_items WHERE id = ?", (item["id"],))
        conn.execute(
            "UPDATE gift_aid_claims SET donation_count = donation_count - 1,"
            " donation_total_cents = donation_total_cents - ?,"
            " reclaim_total_cents = reclaim_total_cents - ?, updated_at = ? WHERE id = ?",
            (item["amount_cents"], item["reclaim_cents"], helpers.now_iso(), claim_id),
        )
    return {
        "gift_aid_claim_id": claim_id,
        "gift_aid_reference": item["reference"],
        "removed_from_draft": draft,
        "repayment_due_cents": 0 if draft else item["reclaim_cents"],
    }


def _refunded(conn: Conn, claim_id: int, end: str) -> int:
    """Reclaim on refunded gifts, including gifts a later rejection released."""
    from .gift_aid import reclaim_for

    rows = conn.execute(
        "SELECT i.amount_cents FROM"
        " (SELECT claim_id, donation_id, amount_cents FROM gift_aid_claim_items UNION ALL"
        " SELECT claim_id, donation_id, amount_cents FROM gift_aid_movements"
        " WHERE kind = 'released' AND moved_on > ?) i"
        " JOIN donations d ON d.id = i.donation_id WHERE i.claim_id = ?"
        " AND d.status = 'refunded' AND d.refunded_on <= ?",
        (end, claim_id, end),
    ).fetchall()
    return sum(reclaim_for(int(row["amount_cents"])) for row in rows)


def present(conn: Conn, claim: Record, end: str) -> None:
    """Restore the membership and payment history visible at close of day."""
    from .gift_aid import reclaim_for

    movements = conn.execute(
        "SELECT * FROM gift_aid_movements WHERE claim_id = ? ORDER BY moved_on, id", (claim["id"],)
    ).fetchall()
    returned = paid = 0
    for entry in movements:
        amount = int(entry["amount_cents"])
        if entry["moved_on"] <= end:
            if entry["kind"] == "returned":
                returned += amount
            elif entry["kind"] == "payment":
                paid += amount
        elif entry["kind"] == "removed":
            claim["donation_count"] += 1
            claim["donation_total_cents"] += amount
            claim["reclaim_total_cents"] += reclaim_for(amount)
    # Older claims retain only the cumulative payment and its last date.
    if claim["paid_on"] and claim["paid_on"] <= end:
        paid = int(claim["paid_cents"])
    terminal = claim["status"] in ("cancelled", "rejected")
    if not terminal or str(claim["updated_at"])[:10] > end:
        if not claim["submitted_on"] or claim["submitted_on"] > end:
            claim.update(status="draft", submitted_on=None)
        elif paid:
            settled = paid + returned >= claim["reclaim_total_cents"]
            claim["status"] = "paid" if settled else "part_paid"
        else:
            claim["status"] = "submitted"
    live = claim["status"] in ("submitted", "part_paid", "paid")
    refunded = _refunded(conn, claim["id"], end) if live else 0
    claim.update(
        paid_cents=paid,
        returned_cents=returned,
        repayment_due_cents=max(0, refunded - returned),
        outstanding_cents=max(0, claim["reclaim_total_cents"] - refunded - paid) if live else 0,
    )


def record_return(
    store: Store, actor: str, claim_id: int, *, amount_cents: int, on: object = None
) -> Record:
    """Record reclaim given back, or taken off a claim before it was paid."""
    from .gift_aid import claim_detail

    actor = helpers.require_actor(actor)
    amount = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=1_000_000_000)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        current = claim_detail(conn, claim_id)
        then = helpers.fetch_dict(conn, "gift_aid_claims", claim_id)
        present(conn, then, day.isoformat())
        last = conn.execute(
            "SELECT MAX(moved_on) FROM gift_aid_movements WHERE claim_id=? AND kind='returned'",
            (claim_id,),
        ).fetchone()[0]
        if day.isoformat() < max(current["created_at"][:10], last or "") or amount > min(
            current["repayment_due_cents"], then["repayment_due_cents"]
        ):
            raise RuleError(
                "return exceeds the amount due on that day or precedes a return. "
                "Use report-gift-aid to check the claim"
            )
        movement(conn, claim_id, "returned", amount, day)
        helpers.audit(conn, actor, "gift_aid.return", "gift_aid_claims", claim_id, str(amount))
        return claim_detail(conn, claim_id)
