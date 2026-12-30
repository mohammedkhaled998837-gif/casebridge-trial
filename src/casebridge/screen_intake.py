"""Clinic screen topic: intake."""

from typing import Any

from . import intakes, matters, scheduling, settings
from .errors import CasebridgeError
from .screen_common import _clinic_timezone, _int_field, _picker, _require_cancel_confirm


def page_intake(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    person_picker = _picker("person_id", "Person", ctx["person_options"])
    return f"""<h2>3. New request, check and accept</h2>
<form method="post" action="/intake"><input type="hidden" name="token" value="{token}">
{person_picker}
<label>Issue area <select name="issue_area">
<option value="housing">housing</option>
<option value="immigration">immigration</option>
<option value="family">family</option>
<option value="benefits">benefits</option>
<option value="employment">employment</option>
<option value="consumer">consumer</option>
<option value="other">other</option></select></label>
<label>Summary <input name="summary"
required></label>
<label>Other side (adverse party)
<input name="adverse_parties" placeholder="One name or more, separated by commas"></label>
<label>Date received <input name="received_on" placeholder="2026-01-05"
required></label>
<button>Save request</button></form>
<form method="post" action="/screen"><input type="hidden" name="token" value="{token}">
<label>Request number <input name="intake_id"
required></label>
<label>Checker staff number <input name="screener_id"
required></label>
<button>Check with clinic choices</button></form>
<form method="post" action="/add-adverse"><input type="hidden" name="token" value="{token}">
<label>Request number <input name="intake_id"
required></label>
<label>New other-side name <input name="name" required></label>
<button>Add other side and recheck conflict now</button></form>
<form method="post" action="/accept"><input type="hidden" name="token" value="{token}">
<label>Request number <input name="intake_id"
required></label>
<label>Case title <input name="title"
required></label>
<label>Open date <input name="opened_on" placeholder="2026-01-06"
required></label>
<label>Owner <input name="lead_staff_id"
required></label>
<label>Supervisor (borderline or conflict)
<input name="supervisor_id"></label>
<label>Supervisor override reason <input name="override_reason"></label>
<button>Accept and open case</button></form>
"""


def page_matter(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    person_picker = _picker("person_id", "Person", ctx["person_options"])
    matter_picker = _picker("matter_id", "Case", ctx["matter_options"])
    return f"""<h2 id="matter">4. Case work</h2>
<form method="post" action="/deadline"><input type="hidden" name="token" value="{token}">
{matter_picker}
<label>Title <input name="title"
required></label>
<label>Due end of day, clinic time <input name="due_on" placeholder="2026-01-20"
required></label>
<label>Owner <input name="owner_id"
required></label>
<button>Deadline</button></form>
<form method="post" action="/document"><input type="hidden" name="token" value="{token}">
<label>Document <input name="document_id"
required></label>
<label>Received on <input name="received_on" placeholder="2026-01-06"
required></label>
<button>Receive document</button></form>
<form method="post" action="/verify-document"><input type="hidden" name="token" value="{token}">
<label>Received document <input name="document_id"
required></label>
<label>Checked by staff <input name="verified_by"
required></label>
<button>Mark document checked</button></form>
<form method="post" action="/appointment"><input type="hidden" name="token" value="{token}">
{person_picker}
<label>Staff
<input name="staff_id"
required></label>
{matter_picker}
<label>Starts, clinic time <input type="datetime-local" name="starts_at"
required></label>
<label>Ends, clinic time <input type="datetime-local" name="ends_at"
required></label>
<label>Clinic longest appointment, hours <input name="max_appointment_hours"
required></label>
<label>Interpreter (if client language differs) <input name="interpreter_id"></label>
<button>Book appointment</button></form>
<form method="post" action="/interpreter"><input type="hidden" name="token" value="{token}">
<label>Interpreter name <input name="name"
required></label>
<label>Languages like ar,en <input name="languages" placeholder="ar,en"
required></label>
<label>Ways like in_person,phone,video <input name="modes"></label>
<button>Add interpreter</button></form>
"""


def handle_intake(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/intake":
        intake = intakes.add_intake(
            screen.store,
            actor,
            person_id=_int_field(form, "person_id"),
            issue_area=form["issue_area"],
            summary=form["summary"],
            received_on=form["received_on"],
            clinic_timezone=_clinic_timezone(screen),
            adverse_parties=[
                part.strip()
                for part in form.get("adverse_parties", "").replace(";", ",").split(",")
                if part.strip()
            ],
        )
        return f"intake id={intake['id']} status={intake['status']}"
    if path == "/screen":
        result = intakes.screen_intake(
            screen.store,
            actor,
            _int_field(form, "intake_id"),
            screener_id=_int_field(form, "screener_id"),
            choices=screen.choices(),
        )
        detail = result.get("eligibility_detail") or {}
        currency = screen.choices().clinic_currency
        limit = settings.format_money(detail.get("limit_cents", 0), currency)
        income = settings.format_money(detail.get("monthly_income_cents", 0), currency)
        hits_text = "; ".join(
            f"{h['kind']}: {h['name']} ~ {h.get('matched_name', '')} "
            f"contact={h.get('contact', '')} "
            f"language={h.get('language', '')} "
            f"matter={h.get('matter_title', '')}"
            f"({h.get('matter_status', '')})"
            for h in result.get("conflict_hits") or []
        )
        return (
            f"eligibility={result['eligibility']} "
            f"conflict={result['conflict_status']} "
            f"conflict_hits=[{hits_text}] "
            f"limit={limit} (limit_cents={detail.get('limit_cents')}) "
            f"income={income} "
            f"(monthly_income_cents={detail.get('monthly_income_cents')})"
        )
    if path == "/add-adverse":
        result = intakes.add_adverse_party(
            screen.store, actor, _int_field(form, "intake_id"), name=form["name"]
        )
        alert = (
            " supervisor alert: conflict hit, a supervisor must decide"
            if result["conflict_status"] == "hit"
            else ""
        )
        return (
            f"intake id={result['id']} status={result['status']} "
            f"conflict={result['conflict_status']} "
            f"adverse={','.join(result['adverse_parties'])}{alert}"
        )
    if path == "/accept":
        matter = intakes.accept_intake(
            screen.store,
            actor,
            _int_field(form, "intake_id"),
            title=form["title"],
            opened_on=form["opened_on"],
            lead_staff_id=_int_field(form, "lead_staff_id"),
            supervisor_id=(
                _int_field(form, "supervisor_id") if form.get("supervisor_id") else None
            ),
            override_reason=form.get("override_reason", ""),
        )
        return f"matter id={matter['id']} status={matter['status']}"
    if path == "/deadline":
        deadline = matters.add_deadline(
            screen.store,
            actor,
            matter_id=_int_field(form, "matter_id"),
            title=form["title"],
            kind="filing",
            due_on=form["due_on"],
            owner_id=_int_field(form, "owner_id"),
        )
        tz_name = screen.choices().clinic_timezone
        cutoff = (
            f" end of day {tz_name}"
            if tz_name
            else " end of day (choose clinic timezone in choices)"
        )
        return f"deadline id={deadline['id']} due_on={deadline['due_on']}{cutoff}"
    if path == "/document":
        doc = matters.receive_document(
            screen.store, actor, _int_field(form, "document_id"), received_on=form["received_on"]
        )
        return f"document id={doc['id']} status={doc['status']}"
    if path == "/verify-document":
        doc = matters.verify_document(
            screen.store,
            actor,
            _int_field(form, "document_id"),
            verified_by=_int_field(form, "verified_by"),
        )
        return f"document id={doc['id']} status={doc['status']}"
    if path == "/appointment":
        starts_at, start_note = screen._clinic_datetime(form["starts_at"], "starts_at")
        ends_at, end_note = screen._clinic_datetime(form["ends_at"], "ends_at")
        from datetime import datetime, timezone as _tz

        if datetime.fromisoformat(starts_at) < datetime.now(_tz.utc):
            raise CasebridgeError("starts_at is in the past; choose a future time")
        appt = scheduling.book_appointment(
            screen.store,
            actor,
            person_id=_int_field(form, "person_id"),
            staff_id=_int_field(form, "staff_id"),
            matter_id=_int_field(form, "matter_id"),
            starts_at=starts_at,
            ends_at=ends_at,
            purpose="Clinic session",
            max_appointment_hours=_int_field(form, "max_appointment_hours"),
            interpreter_id=(
                _int_field(form, "interpreter_id") if form.get("interpreter_id") else None
            ),
        )
        notes = " ".join(n for n in (start_note, end_note) if n)
        return (
            f"appointment id={appt['id']} status={appt['status']} "
            f"starts_at={appt['starts_at']} {notes}"
        ).strip()
    if path == "/interpreter":
        interp = intakes.add_interpreter(
            screen.store,
            actor,
            name=form["name"],
            languages=form["languages"],
            modes=form.get("modes") or "in_person,phone,video",
        )
        return f"interpreter id={interp['id']}"
    if path == "/cancel-appointment":
        _require_cancel_confirm(form)
        appt = scheduling.resolve_appointment(
            screen.store, actor, _int_field(form, "appointment_id"), outcome="cancelled"
        )
        return f"appointment id={appt['id']} status={appt['status']}"
    if path == "/close-matter":
        matter = matters.close_matter(
            screen.store,
            actor,
            _int_field(form, "matter_id"),
            closed_on=form["closed_on"],
            reason=form["reason"],
            force_reason=form.get("force_reason", ""),
        )
        return f"matter id={matter['id']} status={matter['status']}"
    return None
