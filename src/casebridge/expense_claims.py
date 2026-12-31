"""Client expense claims, matter cost summary and disbursements report."""

from datetime import date

from . import helpers, history, listing, travel, validation
from .disbursements import _check_approver, list_disbursements
from .entries import Conn, Counts, Record
from .errors import RuleError, ValidationError
from .settings import UserChoiceSettings
from .store import Store

EXPENSE_CATEGORIES = ("travel", "food", "childcare", "phone", "postage", "other")
EXPENSE_STATUSES = ("submitted", "approved", "rejected", "paid")


def expense_detail(
    conn: Conn,
    claim_id: int,
    *,
    as_of: date | None = None,
    receipt_threshold_cents: int | None = None,
) -> Record:
    claim = helpers.row_dict(helpers.get_row(conn, "client_expense_claims", claim_id))
    day = as_of or date.today()
    history.restore(conn, "client_expense_claims", claim, day)
    helpers.present_payment_as_of(claim, day)
    claim["age_days"] = (day - date.fromisoformat(str(claim["expense_on"]))).days
    claim["stale"] = bool(claim["status"] == "submitted" and claim["age_days"] > 14)
    claim["receipt_missing"] = bool(
        receipt_threshold_cents is not None
        and int(claim["amount_cents"]) >= receipt_threshold_cents
        and not claim["receipt_ref"]
    )
    return claim


def submit_expense_claim(
    store: Store,
    actor: str,
    *,
    person_id: int,
    description: str,
    amount_cents: int,
    category: str = "travel",
    matter_id: int | None = None,
    expense_on: object = None,
    receipt_ref: str = "",
    note: str = "",
    choices: UserChoiceSettings,
) -> Record:
    actor = helpers.require_actor(actor)
    description = validation.require_text(description, "description")
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=1_000_000_000
    )
    category = validation.require_choice(category, "category", EXPENSE_CATEGORIES)
    expense = validation.require_not_future(
        validation.parse_date(expense_on, "expense_on") if expense_on is not None else date.today(),
        "expense_on",
    )
    receipt_ref = validation.optional_text(receipt_ref, "receipt_ref", max_len=120)
    note = validation.optional_text(note, "note")
    if amount_cents >= choices.receipt_threshold_cents and not receipt_ref and not note:
        raise ValidationError(
            f"claims at or over {choices.receipt_threshold_cents} cents "
            "need a receipt reference or a note"
        )
    with store.write() as conn:
        helpers.get_row(conn, "persons", person_id)
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if int(matter["person_id"]) != person_id:
                raise RuleError("the matter does not belong to the claiming person")
        claim_id = helpers.insert_audited(
            conn,
            actor,
            "client_expense_claims",
            "disbursements.expense.submit",
            "person_id matter_id category description amount_cents expense_on receipt_ref note",
            (
                person_id,
                matter_id,
                category,
                description,
                amount_cents,
                expense.isoformat(),
                receipt_ref,
                note,
            ),
            audit_detail=category,
        )
        return expense_detail(
            conn, claim_id, as_of=expense, receipt_threshold_cents=choices.receipt_threshold_cents
        )


def decide_expense_claim(
    store: Store,
    actor: str,
    claim_id: int,
    *,
    decision: str,
    decided_by_staff_id: int,
    choices: UserChoiceSettings,
    on: object = None,
    note: str = "",
) -> Record:
    actor, decision, day, note = helpers.transition_inputs(
        actor, decision, ("approved", "rejected"), on, note, "decision/on/note"
    )
    day = validation.require_not_future(day, "on")
    if decision == "rejected" and not note:
        raise ValidationError("rejecting an expense claim needs a note")
    with store.write() as conn:
        claim = helpers.fetch_status(
            conn,
            "client_expense_claims",
            claim_id,
            "submitted",
            "expense claim",
            "; cannot decide it",
        )
        _check_approver(
            conn,
            decided_by_staff_id,
            requester_id=None,
            amount_cents=int(claim["amount_cents"]),
            choices=choices,
        )
        if day < date.fromisoformat(str(claim["expense_on"])):
            raise ValidationError("decision date cannot precede the expense date")
        # A decision after a reversal stands from the reversal day:
        # dating it earlier would overwrite the reversed decision
        # that still stood on those days.
        helpers.require_order(
            day,
            claim["decision_reversed_on"],
            "decision date cannot precede the decision reversal date",
        )
        helpers.update_audited(
            conn,
            actor,
            "client_expense_claims",
            claim_id,
            f"disbursements.expense.{decision}",
            "status decided_by_staff_id decided_on decision_note",
            (decision, decided_by_staff_id, day.isoformat(), note),
        )
        return expense_detail(conn, claim_id, as_of=day)


def pay_expense_claim(store: Store, actor: str, claim_id: int, *, on: object = None) -> Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        claim = helpers.fetch_status(
            conn, "client_expense_claims", claim_id, "approved", "expense claim", "; cannot pay it"
        )
        if claim["decided_on"] and day < date.fromisoformat(str(claim["decided_on"])):
            raise ValidationError("payment date cannot precede the approval date")
        # Paying again after a reversal stands from the reversal
        # day: dating it earlier would clear the reversal and
        # rewrite the month the first payment was returned in.
        helpers.require_order(
            day,
            claim["payment_reversed_on"],
            "payment date cannot precede the payment reversal date",
        )
        helpers.update_fields(
            conn,
            "client_expense_claims",
            claim_id,
            status="paid",
            paid_on=day.isoformat(),
            payment_reversed_on=None,
        )
        helpers.audit(
            conn, actor, "disbursements.expense.paid", "client_expense_claims", claim_id, ""
        )
        return expense_detail(conn, claim_id, as_of=day)


list_expense_claims = listing.detail_lister(
    "client_expense_claims|expense_on, id|status:str? person_id:int? matter_id:int? as_of:object",
    expense_detail,
    ("day;choice:status;eq:person_id;eq:matter_id", EXPENSE_STATUSES),
)


_COMMITTED = ("approved", "paid", "recovered", "written_off")


def _disbursement_totals(items: list[Record]) -> Record:
    """One money calculation for matter costs and the disbursements report.

    A written-off item that was paid stays paid: the part already
    recovered is recovered money, and only the unrecovered remainder
    is written off.
    """
    return {
        "committed_cents": sum(int(i["amount_cents"]) for i in items if i["status"] in _COMMITTED),
        "paid_cents": sum(
            int(i["amount_cents"])
            for i in items
            if i["status"] in ("paid", "recovered")
            or (i["status"] == "written_off" and i["paid_on"])
        ),
        "recovered_cents": helpers.field_sum(items, "recovered_cents"),
        "outstanding_cents": helpers.field_sum(items, "outstanding_cents"),
        # The detail view already presents each item as of the
        # report day, so a write-off dated after that day carries
        # written_off_cents 0 here instead of rewriting the day.
        "written_off_cents": helpers.field_sum(items, "written_off_cents"),
        "awaiting_decision_cents": sum(
            int(i["amount_cents"]) for i in items if i["status"] == "requested"
        ),
        "approved_unpaid_cents": sum(
            int(i["amount_cents"]) for i in items if i["status"] == "approved"
        ),
    }


def matter_cost_summary(store: Store, *, matter_id: int, as_of: object = None) -> Record:
    """Gross paid costs, with pending amounts and recoveries shown separately."""
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    helpers.get_row(store.conn, "matters", matter_id)
    items = list_disbursements(store, matter_id=matter_id, as_of=day)
    claims = list_expense_claims(store, matter_id=matter_id, as_of=day)
    trips = [c for c in travel.list_claims(store, as_of=day) if c["matter_id"] == matter_id]
    amounts = _disbursement_totals(items)
    client_paid = sum(int(c["amount_cents"]) for c in claims if c["status"] == "paid")
    travel_paid = sum(int(c["total_cents"]) for c in trips if c["status"] == "paid")
    by_category: Counts = {}
    for item in items:
        if item["status"] in _COMMITTED:
            by_category[str(item["category"])] = by_category.get(str(item["category"]), 0) + int(
                item["amount_cents"]
            )
    return {
        "matter_id": matter_id,
        "as_of": day.isoformat(),
        "totals": {
            "disbursements": len(items),
            **amounts,
            "client_expense_paid_cents": client_paid,
            "travel_paid_cents": travel_paid,
            "travel_pending_cents": sum(
                int(c["total_cents"]) for c in trips if c["status"] in ("submitted", "approved")
            ),
            "total_paid_cents": amounts["paid_cents"] + client_paid + travel_paid,
            "client_expense_pending_cents": sum(
                int(c["amount_cents"]) for c in claims if c["status"] in ("submitted", "approved")
            ),
        },
        "committed_by_category_cents": by_category,
        "disbursements": items,
        "expense_claims": claims,
        "travel_claims": trips,
    }


def _disbursements_report_body(store: Store, day: date) -> Record:
    items = list_disbursements(store, as_of=day)
    claims = list_expense_claims(store, as_of=day)
    by_category: Counts = {}
    by_matter: dict[int, int] = {}
    for item in items:
        if item["status"] in _COMMITTED:
            by_category[str(item["category"])] = by_category.get(str(item["category"]), 0) + int(
                item["amount_cents"]
            )
            by_matter[int(item["matter_id"])] = by_matter.get(int(item["matter_id"]), 0) + int(
                item["amount_cents"]
            )
    return {
        "as_of": day.isoformat(),
        "totals": {
            "disbursements": len(items),
            "awaiting_decision": sum(1 for i in items if i["status"] == "requested"),
            **_disbursement_totals(items),
            "recovery_overdue": sum(1 for i in items if i["recovery_overdue"]),
            "expense_claims": len(claims),
            "expense_awaiting_decision": sum(1 for c in claims if c["status"] == "submitted"),
            "expense_approved_unpaid_cents": sum(
                int(c["amount_cents"]) for c in claims if c["status"] == "approved"
            ),
            "expense_paid_cents": sum(
                int(c["amount_cents"]) for c in claims if c["status"] == "paid"
            ),
            "expense_stale": sum(1 for c in claims if c["stale"]),
        },
        "committed_by_category_cents": by_category,
        "committed_by_matter": [
            {"matter_id": matter_id, "amount_cents": amount}
            for matter_id, amount in sorted(by_matter.items(), key=lambda kv: -kv[1])
        ],
        "awaiting_decision": [i for i in items if i["status"] == "requested"],
        "approved_unpaid": [i for i in items if i["status"] == "approved"],
        "recovery_overdue": [i for i in items if i["recovery_overdue"]],
        "stale_expense_claims": [c for c in claims if c["stale"]],
    }


disbursements_report = listing.report_maker(_disbursements_report_body)


def reverse_expense_decision(
    store: Store, actor: str, claim_id: int, *, reason: str, on: object = None
) -> Record:
    """Undo an approve/reject back to submitted; reason audited.

    The reversal is dated and the decision it reverses is kept, so
    a report for a day before the reversal still shows the
    decision that stood then instead of rewriting that month.
    """
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        claim = helpers.get_row(conn, "client_expense_claims", claim_id)
        if claim["status"] not in ("approved", "rejected"):
            raise RuleError(
                f"expense claim {claim_id} is {claim['status']}; no decision to reverse"
            )
        if claim["decided_on"] and day < date.fromisoformat(str(claim["decided_on"])):
            raise ValidationError("decision reversal date cannot precede the decision date")
        history.remember(conn, "client_expense_claims", claim, day)
        helpers.update_fields(
            conn,
            "client_expense_claims",
            claim_id,
            status="submitted",
            decision_reversed_on=day.isoformat(),
            reversed_decision=claim["status"],
            decision_note=reason,
        )
        helpers.audit(
            conn,
            actor,
            "disbursements.expense.decision_reversed",
            "client_expense_claims",
            claim_id,
            reason,
        )
        return expense_detail(conn, claim_id)


def reverse_expense_payment(
    store: Store, actor: str, claim_id: int, *, reason: str, on: object = None
) -> Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        claim = helpers.get_row(conn, "client_expense_claims", claim_id)
        if claim["status"] != "paid":
            raise RuleError(f"expense claim {claim_id} is {claim['status']}; not paid")
        if claim["paid_on"] and day < date.fromisoformat(str(claim["paid_on"])):
            raise ValidationError("reversal date cannot precede the payment date")
        history.remember(conn, "client_expense_claims", claim, day)
        helpers.update_fields(
            conn,
            "client_expense_claims",
            claim_id,
            status="approved",
            payment_reversed_on=day.isoformat(),
        )
        helpers.audit(
            conn,
            actor,
            "disbursements.expense.payment_reversed",
            "client_expense_claims",
            claim_id,
            reason,
        )
        return expense_detail(conn, claim_id)
