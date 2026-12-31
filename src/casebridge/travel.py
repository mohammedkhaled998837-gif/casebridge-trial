"""Staff travel and mileage claims.

Operations only. A claim records one journey: purpose, destination,
mode, distance and the clinic's configured per-kilometre rate, plus
other costs such as fares or parking. The total is plain arithmetic
(distance x rate + other costs) snapshot at claim time, so a later
rate change never rewrites history. Approval is segregated — a
supervisor or coordinator who is not the claimant — and payment is
recorded separately from approval so approved-but-unpaid claims age
visibly. This is not payroll and calculates no pay or tax. Purpose
and destination can identify clients; they never export as a CSV
register and never enter audit details.
"""

from datetime import date, timedelta
from typing import Any

from . import entries, helpers, history, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

MODES = ("car", "motorcycle", "bicycle", "public_transport", "taxi", "other")
DISTANCE_MODES = ("car", "motorcycle", "bicycle")
CLAIM_STATUSES = ("draft", "submitted", "approved", "rejected", "paid", "withdrawn")
APPROVER_ROLES = validation.LEAD_ROLES


def _present_claim_as_of(claim: entries.Record, day: date) -> None:
    """Show the claim as it stood on ``day``, not as it stands now.

    A step dated after the day had not happened then: an April
    payment leaves March approved and unpaid, an April decision
    leaves March submitted and awaiting that decision, and an
    April submission leaves March a draft. Withdrawal records no
    day of its own, so a withdrawn claim whose submission is
    after the day was still a draft then; otherwise its present
    status is left as recorded rather than inventing a day.
    """
    if claim["paid_on"] and str(claim["paid_on"]) > day.isoformat():
        claim["status"] = "approved"
        claim["paid_on"] = None
    if claim["decided_on"] and str(claim["decided_on"]) > day.isoformat():
        claim["status"] = "submitted"
        claim["decided_on"] = None
        claim["approver_staff_id"] = None
        claim["decision_note"] = ""
    if claim["submitted_on"] and str(claim["submitted_on"]) > day.isoformat():
        claim["status"] = "draft"
        claim["submitted_on"] = None


def claim_detail(
    conn: entries.Conn,
    claim_id: int,
    *,
    as_of: date | None = None,
    decision_target_days: int | None = None,
    payment_target_days: int | None = None,
) -> entries.Record:
    """One claim with ages; overdue only against the clinic's own targets.

    Without targets the overdue flags are None (not assessed): the
    program invents no decision or payment target of its own.
    """
    if decision_target_days is not None:
        decision_target_days = validation.require_int(
            decision_target_days, "decision_target_days", minimum=1, maximum=3650
        )
    if payment_target_days is not None:
        payment_target_days = validation.require_int(
            payment_target_days, "payment_target_days", minimum=1, maximum=3650
        )
    day = as_of or date.today()
    claim = helpers.row_dict(helpers.get_row(conn, "travel_claims", claim_id))
    history.restore(conn, "travel_claims", claim, day)
    _present_claim_as_of(claim, day)
    claim.update(
        staff_name=helpers.row_name(conn, "staff", claim["staff_id"]),
        mileage_cents=int(claim["distance_km"]) * int(claim["rate_cents_per_km"]),
    )
    if claim["approver_staff_id"] is not None:
        claim["approver_name"] = str(
            helpers.get_row(conn, "staff", int(claim["approver_staff_id"]))["name"]
        )
    else:
        claim["approver_name"] = None
    claim["awaiting_decision_days"] = (
        entries.days_since(claim, "submitted_on", day)
        if claim["status"] == "submitted" and claim["submitted_on"]
        else None
    )
    claim.update(
        decision_overdue=(
            int(claim["awaiting_decision_days"]) > decision_target_days
            if claim["awaiting_decision_days"] is not None and decision_target_days is not None
            else None
        ),
        awaiting_payment_days=entries.days_since(claim, "decided_on", day)
        if claim["status"] == "approved" and claim["decided_on"]
        else None,
    )
    claim["payment_overdue"] = (
        int(claim["awaiting_payment_days"]) > payment_target_days
        if claim["awaiting_payment_days"] is not None and payment_target_days is not None
        else None
    )
    return claim


def add_claim(
    store: Store,
    actor: str,
    *,
    reference: str,
    staff_id: int,
    purpose: str,
    travelled_on: object,
    destination: str = "",
    mode: str = "car",
    distance_km: int = 0,
    rate_cents_per_km: int = 0,
    other_costs_cents: int = 0,
    matter_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=60).upper()
    purpose = validation.require_text(purpose, "purpose")
    destination = validation.optional_text(destination, "destination", max_len=200)
    mode = validation.require_choice(mode, "mode", MODES)
    travelled = validation.parse_date(travelled_on, "travelled_on")
    if travelled > validation.today():
        raise ValidationError("travelled_on must not be in the future")
    distance_km = validation.require_int(distance_km, "distance_km", minimum=0, maximum=100_000)
    rate_cents_per_km = validation.require_int(rate_cents_per_km, "rate_cents_per_km", 0, 10_000)
    other_costs_cents = validation.require_int(other_costs_cents, "other_costs_cents", 0, 10**9)
    note = validation.optional_text(note, "note")
    if mode in DISTANCE_MODES and distance_km == 0:
        raise ValidationError(f"a {mode} claim must record a distance")
    if mode in DISTANCE_MODES and rate_cents_per_km == 0 and other_costs_cents == 0:
        raise ValidationError("a mileage claim must record the rate applied")
    total = distance_km * rate_cents_per_km + other_costs_cents
    if total == 0:
        raise ValidationError("a travel claim must total more than zero")
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        helpers.check_ref(conn, "matters", matter_id)
        if conn.execute(
            "SELECT id FROM travel_claims WHERE reference = ?", (reference,)
        ).fetchone():
            raise RuleError(f"travel claim {reference} already exists")
        duplicate = conn.execute(
            "SELECT id, reference FROM travel_claims WHERE staff_id = ? AND travelled_on = ?"
            " AND lower(purpose) = lower(?) AND total_cents = ?"
            " AND status NOT IN ('rejected', 'withdrawn')",
            (staff_id, travelled.isoformat(), purpose, total),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(
                f"possible duplicate of claim {duplicate['reference']}"
                " (same staff, date, purpose and total)"
            )
        claim_id = helpers.insert_fields(
            conn,
            "travel_claims",
            "reference staff_id matter_id purpose destination "
            "travelled_on mode distance_km rate_cents_per_km "
            "other_costs_cents total_cents note",
            (
                reference,
                staff_id,
                matter_id,
                purpose,
                destination,
                travelled.isoformat(),
                mode,
                distance_km,
                rate_cents_per_km,
                other_costs_cents,
                total,
                note,
            ),
        )
        return audited(
            conn, actor, "travel.claim_add", "travel_claims", claim_id, claim_detail, reference
        )


def submit_claim(store: Store, actor: str, claim_id: int, *, on: object = None) -> entries.Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        claim = helpers.get_row(conn, "travel_claims", claim_id)
        if claim["status"] != "draft":
            raise StateError(f"claim {claim_id} is {claim['status']}; only drafts submit")
        if day < date.fromisoformat(str(claim["travelled_on"])):
            raise ValidationError("a claim cannot be submitted before the journey")
        helpers.update_fields(
            conn, "travel_claims", claim_id, "status submitted_on", ("submitted", day.isoformat())
        )
        helpers.audit(conn, actor, "travel.claim_submit", "travel_claims", claim_id, "")
        return claim_detail(conn, claim_id, as_of=day)


def decide_claim(
    store: Store,
    actor: str,
    claim_id: int,
    *,
    decision: str,
    approver_staff_id: int,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    decision = validation.require_choice(decision, "decision", ("approved", "rejected"))
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    note = validation.optional_text(note, "note")
    if decision == "rejected" and not note:
        raise ValidationError("rejecting a travel claim requires a note")
    with store.write() as conn:
        claim = helpers.get_row(conn, "travel_claims", claim_id)
        if claim["status"] != "submitted":
            raise StateError(f"claim {claim_id} is {claim['status']}; only submitted claims decide")
        if approver_staff_id == int(claim["staff_id"]):
            raise RuleError("the claimant cannot approve their own travel claim")
        approver = helpers.active_staff(conn, approver_staff_id)
        if str(approver["role"]) not in APPROVER_ROLES:
            raise RuleError("the approver must be a supervisor or coordinator")
        if claim["submitted_on"] and day < date.fromisoformat(str(claim["submitted_on"])):
            raise ValidationError("decision date must not precede submission")
        helpers.update_fields(
            conn,
            "travel_claims",
            claim_id,
            "status approver_staff_id decided_on decision_note",
            (decision, approver_staff_id, day.isoformat(), note),
        )
        helpers.audit(conn, actor, "travel.claim_decide", "travel_claims", claim_id, decision)
        return claim_detail(conn, claim_id, as_of=day)


def pay_claim(store: Store, actor: str, claim_id: int, *, on: object = None) -> entries.Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        claim = helpers.get_row(conn, "travel_claims", claim_id)
        if claim["status"] != "approved":
            raise StateError(f"claim {claim_id} is {claim['status']}; only approved claims pay")
        if claim["decided_on"] and day < date.fromisoformat(str(claim["decided_on"])):
            raise ValidationError("paid_on must not precede the approval")
        helpers.update_fields(
            conn, "travel_claims", claim_id, "status paid_on", ("paid", day.isoformat())
        )
        helpers.audit(conn, actor, "travel.claim_pay", "travel_claims", claim_id, "")
        return claim_detail(conn, claim_id, as_of=day)


def withdraw_claim(store: Store, actor: str, claim_id: int, *, reason: str = "") -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.optional_text(reason, "reason")
    with store.write() as conn:
        claim = helpers.get_row(conn, "travel_claims", claim_id)
        if claim["status"] not in ("draft", "submitted"):
            raise StateError(f"claim {claim_id} is {claim['status']}; cannot withdraw")
        history.remember(conn, "travel_claims", claim)
        helpers.update_fields(
            conn,
            "travel_claims",
            claim_id,
            "status note",
            ("withdrawn", reason or str(claim["note"])),
        )
        return audited(
            conn, actor, "travel.claim_withdraw", "travel_claims", claim_id, claim_detail
        )


def list_claims(
    store: Store, *, staff_id: int | None = None, status: str | None = None, as_of: object = None
) -> list[entries.Record]:
    """Claims travelled by the as-of day, in that day's status.

    The status filter matches the status the claim had on the
    day, so a claim paid in April still lists as submitted in
    March; a journey after the day is not in the list at all.
    """
    if status is not None:
        status = validation.require_choice(status, "status", CLAIM_STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    clauses = ["travelled_on <= ?"]
    params: list[Any] = [day.isoformat()]
    if staff_id is not None:
        helpers.get_row(store.conn, "staff", staff_id)
        clauses.append("staff_id = ?")
        params.append(staff_id)
    rows = store.conn.execute(
        f"SELECT id FROM travel_claims WHERE {' AND '.join(clauses)}"
        " ORDER BY travelled_on DESC, id DESC",
        params,
    ).fetchall()
    claims = [claim_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        claims = [claim for claim in claims if claim["status"] == status]
    return claims


def travel_report(
    store: Store, *, as_of: object = None, decision_target_days: int, payment_target_days: int
) -> entries.Record:
    """Aging report judged only by the clinic's own targets, required."""
    decision_target_days = validation.require_int(
        decision_target_days, "decision_target_days", minimum=1, maximum=3650
    )
    payment_target_days = validation.require_int(
        payment_target_days, "payment_target_days", minimum=1, maximum=3650
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    claims = [
        claim_detail(
            store.conn,
            int(row["id"]),
            as_of=day,
            decision_target_days=decision_target_days,
            payment_target_days=payment_target_days,
        )
        for row in store.conn.execute(
            "SELECT id FROM travel_claims WHERE travelled_on <= ?"
            " ORDER BY travelled_on DESC, id DESC",
            (day.isoformat(),),
        ).fetchall()
    ]
    by_status: dict[str, dict[str, int]] = {}
    for claim in claims:
        bucket = by_status.setdefault(str(claim["status"]), {"claims": 0, "total_cents": 0})
        bucket["claims"] += 1
        bucket["total_cents"] += int(claim["total_cents"])
    return {
        "as_of": day.isoformat(),
        "decision_target_days": decision_target_days,
        "payment_target_days": payment_target_days,
        "by_status": by_status,
        "awaiting_decision": [c for c in claims if c["status"] == "submitted"],
        "decision_overdue": [c for c in claims if c["decision_overdue"]],
        "awaiting_payment": [c for c in claims if c["status"] == "approved"],
        "payment_overdue": [c for c in claims if c["payment_overdue"]],
        "totals": {
            "claims": len(claims),
            "awaiting_decision_cents": sum(
                int(c["total_cents"]) for c in claims if c["status"] == "submitted"
            ),
            "awaiting_payment_cents": sum(
                int(c["total_cents"]) for c in claims if c["status"] == "approved"
            ),
            "paid_cents": sum(int(c["total_cents"]) for c in claims if c["status"] == "paid"),
            "decision_overdue": sum(1 for c in claims if c["decision_overdue"]),
            "payment_overdue": sum(1 for c in claims if c["payment_overdue"]),
        },
    }


def travel_summary(store: Store, *, since: object = None, until: object = None) -> entries.Record:
    """Approved/paid totals by month, staff member and mode."""
    clauses = ["status IN ('approved', 'paid')"]
    params: list[Any] = []
    if since is not None:
        clauses.append("travelled_on >= ?")
        params.append(validation.parse_date(since, "since").isoformat())
    if until is not None:
        clauses.append("travelled_on <= ?")
        params.append(validation.parse_date(until, "until").isoformat())
    where = "WHERE " + " AND ".join(clauses)
    by_month = helpers.rows_dict(
        store.conn.execute(
            "SELECT substr(travelled_on, 1, 7) AS month, COUNT(*) AS claims,"
            " SUM(distance_km) AS distance_km, SUM(total_cents) AS total_cents"
            f" FROM travel_claims {where} GROUP BY month ORDER BY month",
            params,
        ).fetchall()
    )
    by_staff = helpers.rows_dict(
        store.conn.execute(
            "SELECT t.staff_id, s.name AS staff_name, COUNT(*) AS claims,"
            " SUM(t.distance_km) AS distance_km, SUM(t.total_cents) AS total_cents"
            f" FROM travel_claims t JOIN staff s ON s.id = t.staff_id {where}"
            " GROUP BY t.staff_id ORDER BY total_cents DESC",
            params,
        ).fetchall()
    )
    by_mode = helpers.rows_dict(
        store.conn.execute(
            "SELECT mode, COUNT(*) AS claims, SUM(distance_km) AS distance_km,"
            f" SUM(total_cents) AS total_cents FROM travel_claims {where}"
            " GROUP BY mode ORDER BY total_cents DESC",
            params,
        ).fetchall()
    )
    return {
        "by_month": by_month,
        "by_staff": by_staff,
        "by_mode": by_mode,
        "totals": {
            "claims": sum(int(r["claims"]) for r in by_month),
            "distance_km": sum(int(r["distance_km"] or 0) for r in by_month),
            "total_cents": sum(int(r["total_cents"] or 0) for r in by_month),
        },
    }


def stale_drafts(store: Store, *, as_of: object = None, days: int = 60) -> entries.Record:
    """Draft claims never submitted, older than the given age."""
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    days = validation.require_int(days, "days", minimum=1, maximum=730)
    cutoff = (day - timedelta(days=days)).isoformat()
    claims = [
        c for c in list_claims(store, status="draft", as_of=day) if str(c["travelled_on"]) < cutoff
    ]
    return {
        "as_of": day.isoformat(),
        "older_than_days": days,
        "claims": claims,
        "totals": {
            "claims": len(claims),
            "total_cents": sum(int(c["total_cents"]) for c in claims),
        },
    }
