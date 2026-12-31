"""Clinic screen topic: edit."""

from typing import Any

from . import intakes, matters, settings
from .errors import CasebridgeError
from .screen_common import (
    _cancel_confirm_label,
    _clinic_currency,
    _clinic_timezone,
    _int_field,
    _money_field,
    _picker,
    _require_cancel_confirm,
)


def page_edit(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    edit_forms = ctx["edit_forms"]
    matter_picker = _picker("matter_id", "Case", ctx["matter_options"])
    closed_matter_picker = _picker("matter_id", "Closed case", ctx["matter_options"])
    return f"""<h2>7. Fix, cancel and undo</h2>
<h3>Staff and interpreters</h3>
{edit_forms[0]}
<form method="post" action="/deactivate-staff"><input type="hidden" name="token" value="{token}">
<label>Staff <input name="staff_id" required></label>
<button>Stop staff member</button></form>
{edit_forms[1]}
<h3>Requests</h3>
{edit_forms[2]}
<form method="post" action="/cancel-intake"><input type="hidden" name="token" value="{token}">
<label>Request <input name="intake_id" required></label>
<label>Cancel reason <input name="reason" required></label>
{_cancel_confirm_label("Confirm cancelling — check the name and time first")}
<button>Cancel request</button></form>
<form method="post" action="/reset-screening"><input type="hidden" name="token" value="{token}">
<label>Request <input name="intake_id" required></label>
<label>Reason to recheck <input name="reason" required></label>
<button>Undo check and redo it</button></form>
<h3>Cases</h3>
<form method="post" action="/edit-matter"><input type="hidden" name="token" value="{token}">
{matter_picker}
<label>Title (blank = current) <input name="title"></label>
<label>Open date <input name="opened_on"></label>
<label>Owner <input name="lead_staff_id"></label>
<button>Edit case</button></form>
<form method="post" action="/reopen-matter"><input type="hidden" name="token" value="{token}">
{closed_matter_picker}
<label>Reason to reopen <input name="reason" required></label>
<button>Reopen case</button></form>
<h3>Deadlines</h3>
<form method="post" action="/edit-deadline"><input type="hidden" name="token" value="{token}">
<label>Appointment <input name="deadline_id" required></label>
<label>Title <input name="title"></label>
<label>Due <input name="due_on"></label>
<label>Owner <input name="owner_id"></label>
<button>Edit deadline</button></form>
<form method="post" action="/cancel-deadline"><input type="hidden" name="token" value="{token}">
<label>Appointment <input name="deadline_id" required></label>
<label>Date <input name="on" required></label>
<label>Cancel reason <input name="reason" required></label>
{_cancel_confirm_label("Confirm cancelling — check the name and time first")}
<button>Cancel deadline</button></form>
<h3>Documents</h3>
<form method="post" action="/correct-document"><input type="hidden" name="token" value="{token}">
<label>Document <input name="document_id" required></label>
<label>Action <select name="action"><option value="correct">Correct</option>
<option value="unverify">Undo check</option>
<option value="unreceive">Undo receive</option></select></label>
<label>Correct date received <input name="received_on"></label>
<label>Checked by <input name="verified_by"></label>
<button>Fix document</button></form>
<h3>Undo decisions and payments</h3>
<form method="post" action="/reverse-expense-decision">
<input type="hidden" name="token" value="{token}">
<label>Cost claim <input name="claim_id" required></label>
<label>Undo reason <input name="reason" required></label>
<label>Undo date (blank = today) <input name="on" placeholder="2026-01-12"></label>
<button>Undo cost decision</button></form>
<form method="post" action="/reverse-expense-payment">
<input type="hidden" name="token" value="{token}">
<label>Paid claim <input name="claim_id" required></label>
<label>Undo reason <input name="reason" required></label>
<label>Undo date (blank = today) <input name="on" placeholder="2026-01-12"></label>
<button>Undo cost payment</button></form>
<form method="post" action="/reverse-disbursement-decision">
<input type="hidden" name="token" value="{token}">
<label>Payment <input name="disbursement_id" required></label>
<label>Undo reason <input name="reason" required></label>
<label>Undo date (blank = today) <input name="on" placeholder="2026-01-12"></label>
<button>Undo payment decision</button></form>
<form method="post" action="/reverse-disbursement-payment">
<input type="hidden" name="token" value="{token}">
<label>Paid payment <input name="disbursement_id" required></label>
<label>Undo reason <input name="reason" required></label>
<label>Undo date (blank = today) <input name="on" placeholder="2026-01-12"></label>
<button>Undo payment</button></form>"""


def _income_text(screen: Any, minor_units: int) -> str:
    return settings.format_money(minor_units, _clinic_currency(screen))


def handle_edit(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/edit-person":
        person = intakes.update_person(
            screen.store,
            actor,
            _int_field(form, "person_id"),
            full_name=form.get("full_name", ""),
            contact=form.get("contact") or None,
            language=form.get("language", ""),
            household_size=(
                _int_field(form, "household_size") if form.get("household_size") else None
            ),
            monthly_income_cents=(
                _money_field(form, "monthly_income_cents", _clinic_currency(screen))
                if form.get("monthly_income_cents")
                else None
            ),
        )
        return (
            f"person id={person['id']} name={person['full_name']} "
            f"contact={person['contact']} "
            f"income={_income_text(screen, person['monthly_income_cents'])}"
        )
    if path == "/edit-intake":
        intake_id = _int_field(form, "intake_id")
        row = screen.store.conn.execute(
            "SELECT id, summary, issue_area, received_on FROM intakes WHERE id = ?", (intake_id,)
        ).fetchone()
        if row is None:
            raise CasebridgeError(f"intake {intake_id} not found")
        screen._check_stale(form, "intake_version", tuple(row))
        intake = intakes.update_intake(
            screen.store,
            actor,
            intake_id,
            summary=form.get("summary") or row[1],
            issue_area=form.get("issue_area") or row[2],
            received_on=form.get("received_on") or row[3],
            clinic_timezone=_clinic_timezone(screen),
        )
        return f"intake id={intake['id']} status={intake['status']}"
    if path == "/cancel-intake":
        _require_cancel_confirm(form)
        intake = intakes.decline_intake(
            screen.store, actor, _int_field(form, "intake_id"), reason=form["reason"]
        )
        return f"intake id={intake['id']} status={intake['status']}"
    if path == "/reset-screening":
        intake = intakes.reset_screening(
            screen.store, actor, _int_field(form, "intake_id"), reason=form["reason"]
        )
        return f"intake id={intake['id']} status={intake['status']}"
    if path == "/edit-matter":
        matter = matters.update_matter(
            screen.store,
            actor,
            _int_field(form, "matter_id"),
            title=form.get("title", ""),
            opened_on=form.get("opened_on") or None,
            lead_staff_id=(
                _int_field(form, "lead_staff_id") if form.get("lead_staff_id") else None
            ),
        )
        return f"matter id={matter['id']} title={matter['title']}"
    if path == "/reopen-matter":
        matter = matters.reopen_matter(
            screen.store, actor, _int_field(form, "matter_id"), reason=form["reason"]
        )
        return f"matter id={matter['id']} status={matter['status']}"
    if path == "/edit-deadline":
        deadline = matters.update_deadline(
            screen.store,
            actor,
            _int_field(form, "deadline_id"),
            title=form.get("title", ""),
            due_on=form.get("due_on") or None,
            owner_id=(_int_field(form, "owner_id") if form.get("owner_id") else None),
        )
        return f"deadline id={deadline['id']} due_on={deadline['due_on']}"
    if path == "/cancel-deadline":
        _require_cancel_confirm(form)
        deadline = matters.resolve_deadline(
            screen.store,
            actor,
            _int_field(form, "deadline_id"),
            outcome="waived",
            on=form["on"],
            note=form["reason"],
        )
        return f"deadline id={deadline['id']} status={deadline['status']}"
    if path == "/correct-document":
        doc = matters.correct_document(
            screen.store,
            actor,
            _int_field(form, "document_id"),
            action=form["action"],
            received_on=form.get("received_on") or None,
            verified_by=(_int_field(form, "verified_by") if form.get("verified_by") else None),
        )
        return f"document id={doc['id']} status={doc['status']}"
    return None
