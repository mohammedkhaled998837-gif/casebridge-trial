"""Gift Aid claims: declared donations batched once, reclaim derived.

Operations only. A claim covers a stated period and batches every
received donation in it that carries a Gift Aid declaration and has
not already been claimed; the reclaim per donation is derived at the
basic rate (25p per pound, rounded to the nearest penny), never typed
in. A claim is submitted, then paid in full, part-paid or rejected
with the reason named; cancelling or rejecting releases its donations
so they can be claimed again once corrected. Overpayment is refused.
Rejection detail never appears in reports.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

STATUSES = ("draft", "submitted", "paid", "part_paid", "rejected", "cancelled")


def reclaim_for(amount_cents: int) -> int:
    """Basic-rate reclaim: 25% of the donation, nearest penny."""
    return (amount_cents * 25 + 50) // 100


def claim_detail(conn: entries.Conn, claim_id: int) -> entries.Record:
    claim = helpers.row_dict(helpers.get_row(conn, "gift_aid_claims", claim_id))
    claim["items"] = helpers.row_count(conn, "gift_aid_claim_items WHERE claim_id = ?", (claim_id,))
    claim["outstanding_cents"] = (
        int(claim["reclaim_total_cents"]) - int(claim["paid_cents"])
        if claim["status"] in ("submitted", "part_paid")
        else 0
    )
    return claim


def unclaimed_donations(
    conn: entries.Conn, period_start: str, period_end: str, *, as_of: str | None = None
) -> list[entries.Row]:
    # As of a past day, a gift refunded after that day was still
    # received and claimable then; the refund belongs to its own
    # month. Without as_of (claim creation today) only gifts still
    # received count.
    received = (
        "d.status = 'received'"
        if as_of is None
        else "(d.status = 'received'"
        " OR (d.status = 'refunded' AND d.refunded_on IS NOT NULL AND d.refunded_on > ?))"
    )
    params: tuple[str, ...] = (period_start, period_end)
    if as_of is not None:
        params = (as_of, period_start, period_end)
    return conn.execute(
        "SELECT d.id, d.amount_cents, d.received_on FROM donations d"
        f" WHERE d.gift_aid_declared = 1 AND {received}"
        " AND d.received_on BETWEEN ? AND ?"
        " AND d.id NOT IN (SELECT donation_id FROM gift_aid_claim_items)"
        " ORDER BY d.received_on, d.id",
        params,
    ).fetchall()


def create_claim(
    store: Store,
    actor: str,
    *,
    reference: str,
    period_start: object,
    period_end: object,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=60).upper()
    start = validation.parse_date(period_start, "period_start")
    end = validation.require_not_future(
        validation.parse_date(period_end, "period_end"), "period_end"
    )
    if end < start:
        raise ValidationError("period_end cannot be before period_start")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        existing = conn.execute("SELECT reference FROM gift_aid_claims").fetchall()
        if any(
            validation.identity_key(row["reference"]) == validation.identity_key(reference)
            for row in existing
        ):
            raise RuleError(f"gift aid claim {reference} already exists")
        donations = unclaimed_donations(conn, start.isoformat(), end.isoformat())
        if not donations:
            raise RuleError("no unclaimed declared donations in that period")
        donation_total = sum(int(d["amount_cents"]) for d in donations)
        reclaim_total = sum(reclaim_for(int(d["amount_cents"])) for d in donations)
        cur = conn.execute(
            "INSERT INTO gift_aid_claims (reference, period_start, period_end,"
            " donation_count, donation_total_cents, reclaim_total_cents, note,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reference,
                start.isoformat(),
                end.isoformat(),
                len(donations),
                donation_total,
                reclaim_total,
                note,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        claim_id = helpers.last_id(cur)
        for donation in donations:
            conn.execute(
                "INSERT INTO gift_aid_claim_items (claim_id, donation_id, amount_cents,"
                " reclaim_cents, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    claim_id,
                    int(donation["id"]),
                    int(donation["amount_cents"]),
                    reclaim_for(int(donation["amount_cents"])),
                    helpers.now_iso(),
                    helpers.now_iso(),
                ),
            )
        return audited(
            conn,
            actor,
            "gift_aid.claim_create",
            "gift_aid_claims",
            claim_id,
            claim_detail,
            reference,
        )


def submit_claim(
    store: Store, actor: str, claim_id: int, *, submitted_on: object = None, note: str = ""
) -> entries.Record:
    actor, day = helpers.actor_day(actor, submitted_on, "submitted_on")
    day = validation.require_not_future(day, "submitted_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        claim = helpers.get_row(conn, "gift_aid_claims", claim_id)
        if claim["status"] != "draft":
            raise StateError(f"gift aid claim {claim_id} is {claim['status']}; cannot submit")
        if day.isoformat() < str(claim["period_end"]):
            raise ValidationError("a claim cannot be submitted before its period ends")
        conn.execute(
            "UPDATE gift_aid_claims SET status = 'submitted', submitted_on = ?,"
            " note = ?, updated_at = ? WHERE id = ?",
            (day.isoformat(), note, helpers.now_iso(), claim_id),
        )
        return audited(conn, actor, "gift_aid.submit", "gift_aid_claims", claim_id, claim_detail)


def record_payment(
    store: Store,
    actor: str,
    claim_id: int,
    *,
    paid_cents: int,
    paid_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, paid_cents = helpers.actor_int(actor, paid_cents, "paid_cents", 1, 1000000000)
    day = validation.require_not_future(
        validation.parse_date(paid_on, "paid_on") if paid_on is not None else date.today(),
        "paid_on",
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        claim = helpers.get_row(conn, "gift_aid_claims", claim_id)
        if claim["status"] not in ("submitted", "part_paid"):
            raise StateError(f"gift aid claim {claim_id} is {claim['status']}; cannot pay")
        if claim["submitted_on"] and day.isoformat() < str(claim["submitted_on"]):
            raise ValidationError("paid_on cannot be before submitted_on")
        total_paid = int(claim["paid_cents"]) + paid_cents
        if total_paid > int(claim["reclaim_total_cents"]):
            raise RuleError("payment exceeds the reclaim total")
        status = "paid" if total_paid == int(claim["reclaim_total_cents"]) else "part_paid"
        helpers.update_audited(
            conn,
            actor,
            "gift_aid_claims",
            claim_id,
            "gift_aid.payment",
            "status paid_cents paid_on note",
            (status, total_paid, day.isoformat(), note),
            audit_detail=status,
        )
        return claim_detail(conn, claim_id)


def _release(conn: entries.Conn, claim_id: int) -> None:
    conn.execute("DELETE FROM gift_aid_claim_items WHERE claim_id = ?", (claim_id,))


def reject_claim(
    store: Store, actor: str, claim_id: int, *, rejection_detail: str, note: str = ""
) -> entries.Record:
    actor, rejection_detail = helpers.actor_text(actor, rejection_detail, "rejection_detail", 500)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        claim = helpers.get_row(conn, "gift_aid_claims", claim_id)
        if claim["status"] not in ("submitted", "part_paid"):
            raise StateError(f"gift aid claim {claim_id} is {claim['status']}; cannot reject")
        if int(claim["paid_cents"]) > 0:
            raise StateError("a part-paid claim cannot be rejected; record the shortfall")
        _release(conn, claim_id)
        conn.execute(
            "UPDATE gift_aid_claims SET status = 'rejected', rejection_detail = ?,"
            " note = ?, updated_at = ? WHERE id = ?",
            (rejection_detail, note, helpers.now_iso(), claim_id),
        )
        return audited(conn, actor, "gift_aid.reject", "gift_aid_claims", claim_id, claim_detail)


def _cancel_claim_body(
    conn: entries.Conn, claim: entries.Record, claim_id: int, note: str
) -> tuple[entries.Record, str]:
    if claim["status"] != "draft":
        raise StateError(f"gift aid claim {claim_id} is {claim['status']}; cannot cancel")
    _release(conn, claim_id)
    return {"status": "cancelled", "note": note}, ""


cancel_claim = listing.cancel_maker(
    "gift_aid_claims", "gift_aid.cancel", claim_detail, _cancel_claim_body
)


list_claims = listing.detail_lister(
    "gift_aid_claims|period_end, id|status:str?", claim_detail, ("choice:status", STATUSES)
)


list_items = listing.row_lister(
    "gift_aid_claim_items|id|claim_id:int!",
    "id, claim_id, donation_id, amount_cents, reclaim_cents",
    "parent_only:gift_aid_claims:claim_id;eq:claim_id",
)


def _present_claim_as_of(claim: entries.Record, day: date) -> None:
    """Show the claim as it stood on ``day``, not as it stands now.

    A submission dated after the day had not happened then, so the
    claim was still a draft with nothing paid or outstanding; a
    payment dated after the day likewise leaves that day submitted
    and unpaid, so an April payment never rewrites March's report
    (money case 11: a closed month never changes). Rejection and
    cancellation record no day of their own, so those statuses are
    left as recorded rather than inventing a day.
    """
    if claim["submitted_on"] and str(claim["submitted_on"]) > day.isoformat():
        claim["status"] = "draft"
        claim["submitted_on"] = None
        claim["paid_cents"] = 0
        claim["outstanding_cents"] = 0
    elif claim["paid_on"] and str(claim["paid_on"]) > day.isoformat():
        claim["status"] = "submitted"
        claim["paid_cents"] = 0
        claim["outstanding_cents"] = int(claim["reclaim_total_cents"])


def _gift_aid_report_body(store: Store, day: date) -> entries.Record:
    claims = list_claims(store)
    for claim in claims:
        _present_claim_as_of(claim, day)
    rows = [
        {
            "claim_id": c["id"],
            "reference": c["reference"],
            "period_start": c["period_start"],
            "period_end": c["period_end"],
            "status": c["status"],
            "donation_count": c["donation_count"],
            "donation_total_cents": c["donation_total_cents"],
            "reclaim_total_cents": c["reclaim_total_cents"],
            "paid_cents": c["paid_cents"],
            "outstanding_cents": c["outstanding_cents"],
            "submitted_on": c["submitted_on"],
            "days_since_submitted": (
                entries.days_since(c, "submitted_on", day)
                if c["submitted_on"] and c["status"] in ("submitted", "part_paid")
                else None
            ),
        }
        for c in claims
    ]
    unclaimed = unclaimed_donations(
        store.conn, "0001-01-01", day.isoformat(), as_of=day.isoformat()
    )
    by_status = helpers.group_entries(rows, "status")
    return {
        "as_of": day.isoformat(),
        "claims": rows,
        "awaiting_payment": [e for e in rows if e["status"] in ("submitted", "part_paid")],
        "drafts": [e for e in rows if e["status"] == "draft"],
        "claims_by_status": by_status,
        "unclaimed": {
            "donations": len(unclaimed),
            "donation_total_cents": sum(int(d["amount_cents"]) for d in unclaimed),
            "reclaim_available_cents": sum(reclaim_for(int(d["amount_cents"])) for d in unclaimed),
        },
        "totals": {
            "claims": len(rows),
            "reclaim_claimed_cents": sum(
                int(e["reclaim_total_cents"])
                for e in rows
                if e["status"] not in ("cancelled", "rejected")
            ),
            "reclaim_paid_cents": sum(int(e["paid_cents"]) for e in rows),
            "reclaim_outstanding_cents": sum(int(e["outstanding_cents"]) for e in rows),
        },
    }


gift_aid_report = listing.report_maker(_gift_aid_report_body)
