"""Matter disbursements and client expense claims, in integer cents.

Operations only. A disbursement is a case cost the clinic pays out
(court fees, experts, interpreters, travel); a client expense claim
reimburses a client for costs of taking part (travel, childcare,
phone). Both are approved by someone other than the requester, and
larger amounts need a supervisor or coordinator. Recovery of a
disbursement from another party is recorded as money received, never
assumed. Descriptions and payees stay out of CSV register exports.
"""

from datetime import date

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .settings import UserChoiceSettings
from .store import Store

DISBURSEMENT_CATEGORIES = tuple(
    "court_fee expert_report interpreter medical_records travel copying postage "
    "translation other".split()
)
DISBURSEMENT_STATUSES = tuple("requested approved rejected paid recovered written_off".split())
EXPENSE_CATEGORIES = ("travel", "food", "childcare", "phone", "postage", "other")
EXPENSE_STATUSES = ("submitted", "approved", "rejected", "paid")
APPROVER_ROLES = validation.LEAD_ROLES
# Supervisor/receipt thresholds are clinic choices
# (settings.UserChoiceSettings), never invented constants.


def _check_approver(
    conn: entries.Conn,
    approver_id: int,
    *,
    requester_id: int | None,
    amount_cents: int,
    choices: UserChoiceSettings,
) -> None:
    approver = helpers.active_staff(conn, approver_id)
    if requester_id is not None and approver_id == requester_id:
        raise RuleError("the requester cannot approve their own claim")
    if (
        amount_cents >= choices.supervisor_threshold_cents
        and approver["role"] not in APPROVER_ROLES
    ):
        raise RuleError(
            f"amounts at or over {choices.supervisor_threshold_cents} cents "
            "need a supervisor or coordinator"
        )


def _present_movements_as_of(conn: entries.Conn, item: entries.Record, day: date) -> None:
    """Present recovery / write-off as they stood on ``day``.

    Each recovery and the write-off is a dated movement row, so
    money recovered or written off after ``day`` does not rewrite
    that day: the recovered total drops the recoveries dated
    after ``day`` (several partial recoveries each count from
    their own day), and a write-off dated after ``day`` reads as
    the paid or approved item it still was then. Recoveries and
    write-offs recorded before movements existed have no row;
    their day was never recorded, so their stored total stays as
    the undated part instead of an invented date moving it.
    """
    rows = conn.execute(
        "SELECT kind, amount_cents, moved_on FROM disbursement_movements"
        " WHERE disbursement_id = ? ORDER BY moved_on, id",
        (item["id"],),
    ).fetchall()
    recovered_after = sum(
        int(row["amount_cents"])
        for row in rows
        if row["kind"] == "recovery" and str(row["moved_on"]) > day.isoformat()
    )
    item["recovered_cents"] = max(0, helpers.row_int(item, "recovered_cents") - recovered_after)
    written_off_after = any(
        row["kind"] == "written_off" and str(row["moved_on"]) > day.isoformat() for row in rows
    )
    if item["status"] == "written_off" and written_off_after:
        paid_on = item.get("paid_on")
        reversed_on = item.get("payment_reversed_on")
        item["status"] = (
            "paid"
            if paid_on
            and str(paid_on) <= day.isoformat()
            and not (reversed_on and str(reversed_on) <= day.isoformat())
            else "approved"
        )
    elif item["status"] == "recovered" and helpers.row_int(
        item, "recovered_cents"
    ) < helpers.row_int(item, "amount_cents"):
        item["status"] = "paid"
    written_off_rows = [row for row in rows if row["kind"] == "written_off"]
    if item["status"] != "written_off":
        item["written_off_cents"] = 0
    elif written_off_rows:
        item["written_off_cents"] = sum(
            int(row["amount_cents"])
            for row in written_off_rows
            if str(row["moved_on"]) <= day.isoformat()
        )
    else:
        # Undated legacy write-off: the unrecovered remainder.
        item["written_off_cents"] = helpers.row_int(item, "amount_cents") - helpers.row_int(
            item, "recovered_cents"
        )


def _record_movement(
    conn: entries.Conn, disbursement_id: int, kind: str, amount_cents: int, day: date
) -> None:
    """Store one dated recovery / write-off movement row."""
    helpers.insert_fields(
        conn,
        "disbursement_movements",
        disbursement_id=disbursement_id,
        kind=kind,
        amount_cents=amount_cents,
        moved_on=day,
    )


def disbursement_detail(
    conn: entries.Conn, disbursement_id: int, *, as_of: date | None = None
) -> entries.Record:
    item = helpers.row_dict(helpers.get_row(conn, "matter_disbursements", disbursement_id))
    day = as_of or date.today()
    history.restore(conn, "matter_disbursements", item, day)
    _present_movements_as_of(conn, item, day)
    helpers.present_payment_as_of(item, day, undecided_status="requested")
    item["outstanding_cents"] = (
        helpers.row_int(item, "amount_cents") - helpers.row_int(item, "recovered_cents")
        if item["status"] in ("paid", "recovered")
        else 0
    )
    item["age_days"] = (day - helpers.row_date(item, "incurred_on")).days
    item["recovery_overdue"] = bool(
        item["status"] == "paid"
        and item["outstanding_cents"] > 0
        and item["recovery_due_on"] is not None
        and helpers.row_date(item, "recovery_due_on") < day
    )
    item["awaiting_payment_days"] = (
        (day - helpers.row_date(item, "decided_on")).days
        if item["status"] == "approved" and item["decided_on"]
        else 0
    )
    return item


def request_disbursement(
    store: Store,
    actor: str,
    *,
    matter_id: int,
    description: str,
    amount_cents: int,
    requested_by_staff_id: int,
    category: str = "other",
    payee: str = "",
    incurred_on: object = None,
    recovery_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, description = helpers.actor_text(actor, description, "description")
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=1_000_000_000
    )
    category, payee = helpers.choice_note(
        category, "category", DISBURSEMENT_CATEGORIES, payee, note_field="payee", note_max_len=200
    )
    incurred = validation.require_not_future(
        validation.optional_date(incurred_on, "incurred_on") or date.today(), "incurred_on"
    )
    recovery_due = validation.optional_date(recovery_due_on, "recovery_due_on")
    if recovery_due is not None and recovery_due < incurred:
        raise ValidationError("recovery_due_on cannot precede incurred_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        helpers.active_staff(conn, requested_by_staff_id)
        if matter["status"] == "closed" and not note:
            raise RuleError("a disbursement on a closed matter needs a note explaining it")
        disbursement_id = helpers.insert_audited(
            conn,
            actor,
            "matter_disbursements",
            "disbursements.request",
            matter_id=matter_id,
            category=category,
            description=description,
            payee=payee,
            amount_cents=amount_cents,
            incurred_on=incurred,
            requested_by_staff_id=requested_by_staff_id,
            recovery_due_on=recovery_due if recovery_due else None,
            note=note,
            audit_detail=category,
        )
        return disbursement_detail(conn, disbursement_id, as_of=incurred)


def decide_disbursement(
    store: Store,
    actor: str,
    disbursement_id: int,
    *,
    decision: str,
    decided_by_staff_id: int,
    choices: UserChoiceSettings,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor, decision, day, note = helpers.transition_inputs(
        actor, decision, ("approved", "rejected"), on, note, "decision/on/note"
    )
    validation.require_not_future(day, "on")
    if decision == "rejected" and not note:
        raise ValidationError("rejecting a disbursement needs a note")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] != "requested":
            raise StateError(
                f"disbursement {disbursement_id} is {item['status']}; cannot decide it"
            )
        _check_approver(
            conn,
            decided_by_staff_id,
            requester_id=helpers.row_int(item, "requested_by_staff_id"),
            amount_cents=helpers.row_int(item, "amount_cents"),
            choices=choices,
        )
        if day < helpers.row_date(item, "incurred_on"):
            raise ValidationError("decision date cannot precede the incurred date")
        # A decision after a reversal stands from the reversal day:
        # dating it earlier would overwrite the reversed decision
        # that still stood on those days.
        helpers.require_order(
            day,
            item["decision_reversed_on"],
            "decision date cannot precede the decision reversal date",
        )
        helpers.update_audited(
            conn,
            actor,
            "matter_disbursements",
            disbursement_id,
            f"disbursements.{decision}",
            status=decision,
            approved_by_staff_id=decided_by_staff_id,
            decided_on=day,
            decision_note=note,
        )
        return disbursement_detail(conn, disbursement_id, as_of=day)


def pay_disbursement(
    store: Store, actor: str, disbursement_id: int, *, on: object = None
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] != "approved":
            raise StateError(f"disbursement {disbursement_id} is {item['status']}; cannot pay it")
        if item["decided_on"] and day < helpers.row_date(item, "decided_on"):
            raise ValidationError("payment date cannot precede the approval date")
        # Paying again after a reversal stands from the reversal
        # day: dating it earlier would clear the reversal and
        # rewrite the month the first payment was returned in.
        helpers.require_order(
            day,
            item["payment_reversed_on"],
            "payment date cannot precede the payment reversal date",
        )
        helpers.update_fields(
            conn,
            "matter_disbursements",
            disbursement_id,
            status="paid",
            paid_on=day,
            payment_reversed_on=None,
        )
        helpers.audit(
            conn, actor, "disbursements.paid", "matter_disbursements", disbursement_id, ""
        )
        return disbursement_detail(conn, disbursement_id, as_of=day)


def record_recovery(
    store: Store,
    actor: str,
    disbursement_id: int,
    *,
    amount_cents: int,
    on: object = None,
    note: str = "",
) -> entries.Record:
    actor, amount_cents = helpers.actor_int(actor, amount_cents, "amount_cents", 1, 1_000_000_000)
    day, note = helpers.day_note(on, "on", note)
    validation.require_not_future(day, "on")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] != "paid":
            raise StateError(
                f"disbursement {disbursement_id} is {item['status']}; recovery needs a paid item"
            )
        if item["paid_on"] and day < helpers.row_date(item, "paid_on"):
            raise ValidationError("recovery date cannot precede the payment date")
        recovered = helpers.row_int(item, "recovered_cents") + amount_cents
        if recovered > helpers.row_int(item, "amount_cents"):
            raise RuleError("recovery cannot exceed the disbursement amount")
        status = "recovered" if recovered == helpers.row_int(item, "amount_cents") else "paid"
        conn.execute(
            "UPDATE matter_disbursements SET status = ?, recovered_cents = ?,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (status, recovered, note, note, helpers.now_iso(), disbursement_id),
        )
        _record_movement(conn, disbursement_id, "recovery", amount_cents, day)
        helpers.audit(
            conn, actor, "disbursements.recovery", "matter_disbursements", disbursement_id, ""
        )
        return disbursement_detail(conn, disbursement_id, as_of=day)


def write_off_disbursement(
    store: Store,
    actor: str,
    disbursement_id: int,
    *,
    approved_by_staff_id: int,
    reason: str,
    on: object = None,
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason")
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] not in ("approved", "paid"):
            raise StateError(
                f"disbursement {disbursement_id} is {item['status']}; cannot write it off"
            )
        approver = helpers.active_staff(conn, approved_by_staff_id)
        if approver["role"] not in APPROVER_ROLES:
            raise RuleError("only a supervisor or coordinator can write off a disbursement")
        if approved_by_staff_id == helpers.row_int(item, "requested_by_staff_id"):
            raise RuleError("the requester cannot write off their own disbursement")
        if item["paid_on"] and day < helpers.row_date(item, "paid_on"):
            raise ValidationError("write-off date cannot precede the payment date")
        if item["decided_on"] and day < helpers.row_date(item, "decided_on"):
            raise ValidationError("write-off date cannot precede the approval date")
        if item["payment_reversed_on"] and day < helpers.row_date(item, "payment_reversed_on"):
            raise ValidationError("write-off date cannot precede the payment reversal date")
        latest_recovery = conn.execute(
            "SELECT MAX(moved_on) FROM disbursement_movements"
            " WHERE disbursement_id = ? AND kind = 'recovery'",
            (disbursement_id,),
        ).fetchone()[0]
        if latest_recovery and day.isoformat() < str(latest_recovery):
            raise ValidationError("write-off date cannot precede the latest recovery date")
        helpers.update_fields(
            conn,
            "matter_disbursements",
            disbursement_id,
            status="written_off",
            decision_note=reason,
        )
        _record_movement(
            conn,
            disbursement_id,
            "written_off",
            helpers.row_int(item, "amount_cents") - helpers.row_int(item, "recovered_cents"),
            day,
        )
        helpers.audit(
            conn, actor, "disbursements.written_off", "matter_disbursements", disbursement_id, ""
        )
        return disbursement_detail(conn, disbursement_id, as_of=day)


list_disbursements = listing.detail_lister(
    "matter_disbursements|incurred_on, id|status:str? matter_id:int? category:str? as_of:object",
    disbursement_detail,
    (
        "day;choice:status;eq:matter_id;choice:category",
        DISBURSEMENT_STATUSES,
        DISBURSEMENT_CATEGORIES,
    ),
)


from .expense_claims import (  # noqa: E402
    decide_expense_claim as decide_expense_claim,
    disbursements_report as disbursements_report,
    expense_detail as expense_detail,
    list_expense_claims as list_expense_claims,
    matter_cost_summary as matter_cost_summary,
    pay_expense_claim as pay_expense_claim,
    reverse_expense_payment as reverse_expense_payment,
    submit_expense_claim as submit_expense_claim,
)


def reverse_disbursement_decision(
    store: Store, actor: str, disbursement_id: int, *, reason: str, on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] not in ("approved", "rejected"):
            raise StateError(
                f"disbursement {disbursement_id} is {item['status']}; no decision to reverse"
            )
        if item["decided_on"] and day < helpers.row_date(item, "decided_on"):
            raise ValidationError("decision reversal date cannot precede the decision date")
        # decided_on and the approver stay: the reversal is its own
        # dated movement, so a report for the decision month still
        # shows the decision that stood then.
        history.remember(conn, "matter_disbursements", item, day)
        helpers.update_fields(
            conn,
            "matter_disbursements",
            disbursement_id,
            status="requested",
            decision_reversed_on=day,
            reversed_decision=item["status"],
            decision_note=reason,
        )
        helpers.audit(
            conn,
            actor,
            "disbursements.decision_reversed",
            "matter_disbursements",
            disbursement_id,
            reason,
        )
        return disbursement_detail(conn, disbursement_id)


def reverse_disbursement_payment(
    store: Store, actor: str, disbursement_id: int, *, reason: str, on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    day = validation.require_not_future(validation.as_of_day(on, "on"), "on")
    with store.write() as conn:
        item = helpers.get_row(conn, "matter_disbursements", disbursement_id)
        if item["status"] != "paid":
            raise StateError(f"disbursement {disbursement_id} is {item['status']}; not paid")
        if helpers.row_int(item, "recovered_cents"):
            raise RuleError("recovery already recorded; reverse recovery first")
        if item["paid_on"] and day < helpers.row_date(item, "paid_on"):
            raise ValidationError("reversal date cannot precede the payment date")
        # paid_on stays: the reversal is its own dated movement, so
        # a report for the payment month still shows it paid.
        history.remember(conn, "matter_disbursements", item, day)
        helpers.update_fields(
            conn,
            "matter_disbursements",
            disbursement_id,
            status="approved",
            payment_reversed_on=day,
        )
        helpers.audit(
            conn,
            actor,
            "disbursements.payment_reversed",
            "matter_disbursements",
            disbursement_id,
            reason,
        )
        return disbursement_detail(conn, disbursement_id)
