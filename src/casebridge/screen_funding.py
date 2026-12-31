"""Clinic screen topic: funding."""

from typing import Any

from . import funding, volunteers
from .screen_common import _int_field, _money_field


def page_funding(screen: Any, ctx: dict[str, Any]) -> str:
    """Funding forms; grant money carries ``step="any"`` because it
    is in the grant's own currency, unknown when the page renders,
    so no fixed step could accept 75.500 KWD and 75 JPY alike. The
    server still parses at that currency's exact exponent."""
    token = ctx["token"]
    return f"""<h2>Money and volunteers</h2>
<form method="post" action="/programme"><input type="hidden" name="token" value="{token}">
<label>Programme name <input name="name" required></label>
<button>Add programme</button></form>
<form method="post" action="/grant"><input type="hidden" name="token" value="{token}">
<label>Programme number <input name="programme_id" required></label>
<label>Funder <input name="funder" required></label>
<label>Amount (75 = 75.00 whole units) <input name="amount_cents" step="any" required></label>
<label>Currency ISO 4217 <input name="currency" required></label>
<label>Reference <input name="reference"></label>
<button>Save grant</button></form>
<form method="post" action="/grant-budget"><input type="hidden" name="token" value="{token}">
<label>Grant number <input name="grant_id" required></label>
<label>Budget category (clinic choice) <input name="category" required></label>
<label>Set aside (75 = 75.00 whole units) <input name="allocated_cents" step="any" required></label>
<button>Budget line</button></form>
<form method="post" action="/grant-expense"><input type="hidden" name="token" value="{token}">
<label>Grant number <input name="grant_id" required></label>
<label>Category <input name="category" required></label>
<label>Amount (75 = 75.00 whole units) <input name="amount_cents" step="any" required></label>
<label>Payment date <input name="spent_on" required></label>
<label>Description <input name="description" required></label>
<label>Replaces voided cost number <input name="replaces"></label>
<label><input type="checkbox" name="separate" value="yes"> Separate purchase</label>
<button>Grant cost</button></form>
<form method="post" action="/volunteer"><input type="hidden" name="token" value="{token}">
<label>Volunteer name <input name="full_name" required></label>
<label>Applied date <input name="applied_on" required></label>
<label>Contact <input name="contact"></label>
<label>Languages <input name="languages"></label>
<button>Save volunteer</button></form>
<form method="post" action="/volunteer-training"><input type="hidden" name="token" value="{token}">
<label>Volunteer number <input name="volunteer_id" required></label>
<label>Type <input name="kind" required></label>
<label>Cycle <input name="course" required></label>
<label>Done date <input name="completed_on" required></label>
<label>Valid months (clinic choice) <input name="valid_months" required></label>
<button>Save training</button></form>
<form method="post" action="/volunteer-hours"><input type="hidden" name="token" value="{token}">
<label>Volunteer number <input name="volunteer_id" required></label>
<label>Work date <input name="worked_on" required></label>
<label>Minutes <input name="minutes" required></label>
<label>Activity <input name="activity" required></label>
<button>Save hours</button></form>
"""


def _grant_currency(screen: Any, form: dict[str, str]) -> str:
    row = screen.store.conn.execute(
        "SELECT currency FROM grants WHERE id = ?", (_int_field(form, "grant_id"),)
    ).fetchone()
    return str(row[0]) if row else ""


def handle_funding(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/programme":
        result = funding.add_programme(screen.store, actor, name=form["name"])
        return f"programme id={result['id']}"
    if path == "/grant":
        result = funding.add_grant(
            screen.store,
            actor,
            programme_id=_int_field(form, "programme_id"),
            funder=form["funder"],
            amount_cents=_money_field(form, "amount_cents", form.get("currency", "")),
            currency=form["currency"],
            reference=form.get("reference", ""),
        )
        return f"grant id={result['id']} currency={result['currency']}"
    if path == "/grant-budget":
        result = funding.set_budget_line(
            screen.store,
            actor,
            _int_field(form, "grant_id"),
            category=form["category"],
            allocated_cents=_money_field(form, "allocated_cents", _grant_currency(screen, form)),
        )
        return f"budget line category={result['category']}"
    if path == "/grant-expense":
        result = funding.add_expense(
            screen.store,
            actor,
            _int_field(form, "grant_id"),
            category=form["category"],
            amount_cents=_money_field(form, "amount_cents", _grant_currency(screen, form)),
            spent_on=form["spent_on"],
            description=form["description"],
            replaces=_int_field(form, "replaces") if form.get("replaces", "").strip() else None,
            separate=form.get("separate") == "yes",
        )
        return f"grant expense id={result['id']}"
    if path == "/volunteer":
        result = volunteers.add_volunteer(
            screen.store,
            actor,
            full_name=form["full_name"],
            applied_on=form["applied_on"],
            contact=form.get("contact", ""),
            languages=form.get("languages", ""),
        )
        return f"volunteer id={result['id']} status={result['status']}"
    if path == "/volunteer-training":
        result = volunteers.record_training(
            screen.store,
            actor,
            _int_field(form, "volunteer_id"),
            kind=form["kind"],
            course=form["course"],
            completed_on=form["completed_on"],
            valid_months=_int_field(form, "valid_months"),
        )
        return f"training id={result['id']} expires={result['expires_on']}"
    if path == "/volunteer-hours":
        result = volunteers.log_hours(
            screen.store,
            actor,
            _int_field(form, "volunteer_id"),
            worked_on=form["worked_on"],
            minutes=_int_field(form, "minutes"),
            activity=form["activity"],
        )
        return f"hours id={result['id']} minutes={result['minutes']}"
    return None
