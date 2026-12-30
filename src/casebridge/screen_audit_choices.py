"""Clinic screen topic: audit choices."""

from pathlib import Path
from typing import Any

from . import clinic_currency, helpers, settings
from .errors import CasebridgeError
from .screen_common import _int_field, _money_field


def page_audit(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    return f"""<h2>Audit log</h2>
<form method="post" action="/audit-search"><input type="hidden" name="token" value="{token}">
<label>Actor <input name="audit_actor"></label>
<label>Action <input name="action" placeholder="person.update"></label>
<label>Record type <input name="entity" placeholder="persons"></label>
<label>From date <input name="since"></label>
<label>To date <input name="until"></label>
<button>Search audit log</button></form>
<p>Warning: Any local user on this machine can open this screen; close it when done.</p>
"""


def page_choices(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    cur_currency = ctx["cur_currency"]
    # Money limits display in entry units of the clinic currency, the
    # exact text saving parses back; dividing by 100 here rescaled
    # every limit on an unchanged resave in JPY (rejected) or KWD (x10).
    cv = {
        k: (
            settings.format_entry_money(v, cur_currency)
            if k.endswith("_cents") and isinstance(v, int)
            else v
        )
        for k, v in ctx["cv"].items()
    }
    cur_timezone = ctx["cur_timezone"]
    return f"""<h2>0. Clinic choices</h2>
<form method="post" action="/choices"><input type="hidden" name="token" value="{token}">
<input type="hidden" name="choices_version" value="{screen._choices_version()}">
<label>Base income limit (example 1800 = 1800.00 whole units)
<input name="eligibility_base_cents" value="{cv.get("eligibility_base_cents", "")}"
required></label>
<label>Extra per person (example 650 = 650.00 whole units)
<input name="eligibility_per_person_cents" value="{cv.get("eligibility_per_person_cents", "")}"
required></label>

<label>Borderline percent (100 or more; example 120 means up to 120% of the limit is borderline) 
<input name="eligibility_borderline_percent" value="{cv.get("eligibility_borderline_percent", "")}"
min="100" required>
</label>
<label>Staff capacity (most open cases for one staff member at a time)
<input name="staff_capacity" value="{cv.get("staff_capacity", "")}"
required></label>
<label>Receipt limit (example 25 = 25.00 whole units; at or above it a receipt is needed)
<input name="receipt_threshold_cents" value="{cv.get("receipt_threshold_cents", "")}"
required></label>
<label>Supervisor approval limit (example 500 = 500.00 whole units; above it a supervisor is needed)
<input name="supervisor_threshold_cents" value="{cv.get("supervisor_threshold_cents", "")}"
required></label>
<label>Small cell (smallest count shown in reports; smaller counts stay hidden for privacy)
<input name="small_cell_threshold" value="{cv.get("small_cell_threshold", "")}"
required></label>
<label>Attention window in days
<input name="attention_within_days" value="{cv.get("attention_within_days", "")}"
required></label>
<label>Clinic currency (ISO 4217 code like EGP, GBP or JPY)
<input name="clinic_currency" value="{cur_currency}" placeholder="EGP"></label>
<label>Clinic time zone (IANA name like Africa/Cairo or Europe/London)
<input name="clinic_timezone" value="{cur_timezone}" placeholder="Africa/Cairo"></label>
<button>Save clinic choices</button></form>
"""


def handle_audit_choices(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/audit-search":
        tz_name = ""
        try:
            tz_name = screen.choices().clinic_timezone
        except CasebridgeError:
            pass
        rows = helpers.list_audit(
            screen.store,
            entity=form.get("entity") or None,
            actor=form.get("audit_actor") or None,
            action=form.get("action") or None,
            since=form.get("since") or None,
            until=form.get("until") or None,
            timezone_name=tz_name,
            limit=50,
        )
        chain = helpers.verify_audit_chain(screen.store)
        lines = "; ".join(
            f"#{r['id']} {r.get('created_at_local') or r['created_at']} "
            f"{r['actor']} {r['action']} {r['entity']}:{r['entity_id']} "
            f"{r['detail']}"
            for r in rows
        )
        return (
            f"audit results={len(rows)} chain_ok={chain['ok']} checked={chain['checked']} {lines}"
        ).strip()
    if path == "/choices":
        import json

        fields = (
            "eligibility_base_cents",
            "eligibility_per_person_cents",
            "eligibility_borderline_percent",
            "staff_capacity",
            "receipt_threshold_cents",
            "supervisor_threshold_cents",
            "small_cell_threshold",
            "attention_within_days",
        )
        shown = form.get("choices_version", "")
        if shown and shown != screen._choices_version():
            raise CasebridgeError(
                "stale page: clinic choices changed in another tab; reload the page and try again"
            )
        tz_name = (form.get("clinic_timezone") or "").strip()
        before = {}
        try:
            before = json.loads(Path(screen.choices_path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            pass
        currency = (
            (form.get("clinic_currency") or "").strip().upper()
            or clinic_currency.saved_currency(screen.store.conn)
            or str(before.get("clinic_currency") or "").upper()
        )
        data: dict[str, object] = {
            field: (
                _money_field(form, field, currency)
                if field.endswith("_cents")
                else _int_field(form, field)
            )
            for field in fields
        }
        settings.UserChoiceSettings(
            **{field: int(str(value)) for field, value in data.items()},
            clinic_timezone=tz_name,
            clinic_currency=currency,
        )  # validate; no poisoning
        # The database keeps one saved clinic currency; changing it
        # while amounts exist is refused before anything is written.
        currency = clinic_currency.set_currency(
            screen.store.conn, currency, previous=str(before.get("clinic_currency") or "")
        )
        if tz_name:
            data["clinic_timezone"] = tz_name
        if currency:
            data["clinic_currency"] = currency
        tmp = Path(screen.choices_path).with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(screen.choices_path)
        changes = "; ".join(
            f"{key}: {before.get(key)} -> {value}"
            for key, value in data.items()
            if before.get(key) != value
        )
        with screen.store.write() as conn:
            helpers.audit(conn, actor, "clinic.choices", "choices", 0, changes or "no change")
        screen.choices()
        return "clinic choices saved"
    return None
