"""Clinic screen topic: retention."""

from typing import Any

from . import data_protection, reminders, retention
from .screen_common import _int_field, _picker


def page_retention(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    person_picker_optional = _picker("person_id", "Person", ctx["person_options"], required=False)
    return f"""<h2>Keeping records, data requests and reminders</h2>
<form method="post" action="/retention-policy"><input type="hidden" name="token" value="{token}">
<label>Record type <select name="record_type">
<option value="matter">Case</option>
<option value="intake">Refused request</option>
<option value="document">Document</option>
<option value="referral">Referral</option></select></label>
<label>Months to keep <input name="retain_months" required></label>
<label>Action <select name="action">
<option value="review">Review</option>
<option value="destroy">Destroy</option>
<option value="archive">Archive</option></select></label>
<button>Save keeping policy</button></form>
<form method="post" action="/retention-generate"><input type="hidden" name="token" value="{token}">
<button>Make keeping schedule</button></form>
<form method="post" action="/retention-destroy"><input type="hidden" name="token" value="{token}">
<label>Keeping item number <input name="item_id" required></label>
<label>Destroy date <input name="destroyed_on" required></label>
<label>Method <input name="method" required></label>
<label>Approved by staff <input name="approved_by" required></label>
<button>Destroy and hide identity</button></form>
<form method="post" action="/data-request"><input type="hidden" name="token" value="{token}">
<label>Type <select name="kind">
<option value="access">See</option>
<option value="erasure">Erase</option>
<option value="rectification">Correct</option></select></label>
<label>Requester name <input name="requester_name" required></label>
{person_picker_optional}
<label>Date received <input name="received_on" required></label>
<label>Due days (clinic choice) <input name="due_days" required></label>
<button>Save data request</button></form>
<form method="post" action="/reminder"><input type="hidden" name="token" value="{token}">
<label>Appointment number <input name="appointment_id" required></label>
<label>Reminder date <input name="scheduled_on" required></label>
<label>Channel <select name="channel">
<option value="sms">Message</option>
<option value="email">Email</option>
<option value="phone">Phone</option>
<option value="letter">Letter</option>
<option value="in_person">In person</option></select></label>
<label>Language <input name="language" required></label>
<label>Consent basis <select name="consent_basis">
<option value="explicit">Explicit</option>
<option value="contract">Contract</option>
<option value="legitimate_interest">Legitimate interest</option></select></label>
<label>Contact detail <input name="contact_detail"></label>
<button>Schedule reminder</button></form>
<form method="post" action="/reminder-attempt"><input type="hidden" name="token" value="{token}">
<label>Reminder number <input name="reminder_id" required></label>
<label>Attempt staff <input name="attempted_by_staff_id" required></label>
<label>Result <select name="outcome">
<option value="delivered">Reached</option>
<option value="no_answer">No reply</option>
<option value="failed">Failed</option>
<option value="wrong_contact">Wrong contact</option></select></label>
<label>Attempt date <input name="attempted_on" required></label>
<label>Most attempts (clinic choice) <input name="max_attempts" required></label>
<button>Save attempt</button></form>
"""


def handle_retention(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/retention-policy":
        result = retention.set_policy(
            screen.store,
            actor,
            record_type=form["record_type"],
            retain_months=_int_field(form, "retain_months"),
            action=form.get("action", "review"),
        )
        return (
            f"retention policy {result['record_type']} "
            f"months={result['retain_months']} "
            f"{result.get('warning', '')}"
        ).strip()
    if path == "/retention-generate":
        result = retention.generate_schedule(screen.store, actor)
        return f"retention created={result['created']}"
    if path == "/retention-destroy":
        result = retention.destroy_item(
            screen.store,
            actor,
            _int_field(form, "item_id"),
            destroyed_on=form["destroyed_on"],
            method=form["method"],
            approved_by=_int_field(form, "approved_by"),
        )
        return f"destroyed item={result['id']} anonymised={result.get('anonymised')}"
    if path == "/data-request":
        result = data_protection.add_request(
            screen.store,
            actor,
            kind=form["kind"],
            requester_name=form["requester_name"],
            received_on=form["received_on"],
            person_id=(_int_field(form, "person_id") if form.get("person_id") else None),
            due_days=_int_field(form, "due_days"),
        )
        return f"data request id={result['id']} due_on={result['due_on']}"
    if path == "/reminder":
        result = reminders.add_reminder(
            screen.store,
            actor,
            appointment_id=_int_field(form, "appointment_id"),
            scheduled_on=form["scheduled_on"],
            channel=form["channel"],
            language=form["language"],
            consent_basis=form["consent_basis"],
            contact_detail=form.get("contact_detail", ""),
        )
        return f"reminder id={result['id']} status={result['status']}"
    if path == "/reminder-attempt":
        result = reminders.record_attempt(
            screen.store,
            actor,
            _int_field(form, "reminder_id"),
            attempted_by_staff_id=_int_field(form, "attempted_by_staff_id"),
            outcome=form["outcome"],
            attempted_on=form["attempted_on"],
            max_attempts=_int_field(form, "max_attempts"),
        )
        return f"attempt id={result['id']} reminder_status={result['reminder_status']}"
    return None
