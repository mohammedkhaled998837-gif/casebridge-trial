"""Clinic screen topic: expense."""

from typing import Any

from . import disbursements, expense_claims
from .screen_common import (
    _cancel_confirm_label,
    _clinic_currency,
    _int_field,
    _money_field,
    _picker,
)


def page_expense(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    person_picker = _picker("person_id", "Person", ctx["person_options"])
    matter_picker = _picker("matter_id", "Case", ctx["matter_options"])
    return f"""<h2>5. Costs, payments and cancelling</h2>
<h3>Costs and payments out</h3>
<form method="post" action="/expense"><input type="hidden" name="token" value="{token}">
{person_picker}
<label>Description <input name="description"
required></label>
<label>Amount (75 = 75.00 whole units) <input name="amount_cents"
required></label>
<label>Date <input name="expense_on" placeholder="2026-01-20"
required></label>
<label>Receipt reference
<input name="receipt_ref"></label>
<button>Save cost</button></form>
<form method="post" action="/disbursement"><input type="hidden" name="token" value="{token}">
{matter_picker}
<label>Description <input name="description"
required></label>
<label>Amount (75 = 75.00 whole units) <input name="amount_cents"
required></label>
<label>Requested by staff <input name="requested_by_staff_id"
required></label>
<label>Payment date <input name="incurred_on" placeholder="2026-01-10"
required></label>
<button>Ask for case payment</button></form>
<h3>Decisions and paying</h3>
<form method="post" action="/disbursement-decide"><input type="hidden" name="token" value="{token}">
<label>Payment <input name="disbursement_id"
required></label>
<label>Decision <select name="decision">
<option value="approved">Approve</option>
<option value="rejected">Refuse</option></select></label>
<label>Approved by <input name="decided_by_staff_id"
required></label>
<label>Date <input name="on" placeholder="2026-01-11"
required></label>
<label>Note (needed to refuse) <input name="note"></label>
<button>Payment decision</button></form>
<form method="post" action="/expense-decide"><input type="hidden" name="token" value="{token}">
<label>Cost claim <input name="claim_id"
required></label>
<label>Decision <select name="decision">
<option value="approved">Approve</option>
<option value="rejected">Refuse</option></select></label>
<label>Approved by <input name="decided_by_staff_id"
required></label>
<label>Date <input name="on" placeholder="2026-01-11"
required></label>
<label>Note (needed to refuse) <input name="note"></label>
<button>Cost decision</button></form>
<form method="post" action="/expense-pay"><input type="hidden" name="token" value="{token}">
<label>Approved cost claim <input name="claim_id"
required></label>
<label>Pay date <input name="on" placeholder="2026-01-12"
required></label>
<button>Pay cost (once)</button></form>
<form method="post" action="/pay"><input type="hidden" name="token" value="{token}">
<label>Approved payment <input name="disbursement_id"
required></label>
<label>Pay date <input name="on" placeholder="2026-01-15"
required></label>
<button>Pay (once only)</button></form>
<h3>Cancel and close</h3>
<form method="post" action="/cancel-appointment"><input type="hidden" name="token" value="{token}">
<label>Appointment <input name="appointment_id"
required></label>
{_cancel_confirm_label("Confirm cancelling — check the name and time first")}
<button>Cancel appointment</button></form>
<form method="post" action="/close-matter"><input type="hidden" name="token" value="{token}">
{matter_picker}
<label>Close date <input name="closed_on" placeholder="2026-01-20"
required></label>
<label>Reason <input name="reason"
required></label>
<label>Reason to close despite blockers (if any) <input name="force_reason"></label>
<button>Close case</button></form>
"""


def handle_expense(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/expense":
        claim = expense_claims.submit_expense_claim(
            screen.store,
            actor,
            person_id=_int_field(form, "person_id"),
            description=form["description"],
            amount_cents=_money_field(form, "amount_cents", _clinic_currency(screen)),
            expense_on=form["expense_on"],
            receipt_ref=form.get("receipt_ref", ""),
            choices=screen.choices(),
        )
        return f"expense id={claim['id']} status={claim['status']}"
    if path == "/disbursement":
        item = disbursements.request_disbursement(
            screen.store,
            actor,
            matter_id=_int_field(form, "matter_id"),
            description=form["description"],
            amount_cents=_money_field(form, "amount_cents", _clinic_currency(screen)),
            requested_by_staff_id=_int_field(form, "requested_by_staff_id"),
            incurred_on=form["incurred_on"],
        )
        return f"disbursement id={item['id']} status={item['status']}"
    if path == "/disbursement-decide":
        item = disbursements.decide_disbursement(
            screen.store,
            actor,
            _int_field(form, "disbursement_id"),
            decision=form["decision"],
            decided_by_staff_id=_int_field(form, "decided_by_staff_id"),
            choices=screen.choices(),
            on=form["on"],
            note=form.get("note", ""),
        )
        return f"disbursement id={item['id']} status={item['status']}"
    if path == "/expense-decide":
        claim = expense_claims.decide_expense_claim(
            screen.store,
            actor,
            _int_field(form, "claim_id"),
            decision=form["decision"],
            decided_by_staff_id=_int_field(form, "decided_by_staff_id"),
            choices=screen.choices(),
            on=form["on"],
            note=form.get("note", ""),
        )
        return f"expense id={claim['id']} status={claim['status']}"
    if path == "/expense-pay":
        claim = expense_claims.pay_expense_claim(
            screen.store, actor, _int_field(form, "claim_id"), on=form["on"]
        )
        return f"expense id={claim['id']} status={claim['status']}"
    if path == "/pay":
        paid = disbursements.pay_disbursement(
            screen.store, actor, _int_field(form, "disbursement_id"), on=form["on"]
        )
        return f"disbursement id={paid['id']} status={paid['status']}"
    if path == "/reverse-expense-decision":
        claim = expense_claims.reverse_expense_decision(
            screen.store,
            actor,
            _int_field(form, "claim_id"),
            reason=form["reason"],
            on=form.get("on") or None,
        )
        return f"expense id={claim['id']} status={claim['status']}"
    if path == "/reverse-expense-payment":
        claim = expense_claims.reverse_expense_payment(
            screen.store,
            actor,
            _int_field(form, "claim_id"),
            reason=form["reason"],
            on=form.get("on") or None,
        )
        return f"expense id={claim['id']} status={claim['status']}"
    if path == "/reverse-disbursement-decision":
        item = disbursements.reverse_disbursement_decision(
            screen.store,
            actor,
            _int_field(form, "disbursement_id"),
            reason=form["reason"],
            on=form.get("on") or None,
        )
        return f"disbursement id={item['id']} status={item['status']}"
    if path == "/reverse-disbursement-payment":
        item = disbursements.reverse_disbursement_payment(
            screen.store,
            actor,
            _int_field(form, "disbursement_id"),
            reason=form["reason"],
            on=form.get("on") or None,
        )
        return f"disbursement id={item['id']} status={item['status']}"
    return None
