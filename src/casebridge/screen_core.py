"""Screen page/edit/datetime sections (split from screen)."""

import html
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from . import reports
from .errors import CasebridgeError
from .screen_audit_choices import page_audit, page_choices
from .screen_common import _a11y_page, _clinic_timezone
from .screen_day import page_end_day, page_tail
from .screen_edit import page_edit
from .screen_expense import page_expense
from .screen_funding import page_funding
from .screen_import import page_import, page_search
from .screen_intake import page_intake, page_matter
from .screen_premises import page_premises
from .screen_retention import page_retention
from .screen_staff import page_actor, page_header, page_print, page_staff
from .screen_today import page_today
from .screen_waitlist import page_waitlist
from .settings import UserChoiceSettings
from .store import Store

if TYPE_CHECKING:
    pass


class ScreenCoreMixin:
    """Page rendering sections; state lives on Screen."""

    store: Store
    lock: threading.Lock
    token: str
    preview: dict[str, tuple[str, str]]
    actor_staff_id: int | None

    def _version(self, values: tuple[object, ...]) -> str:
        raise NotImplementedError

    def choices(self) -> UserChoiceSettings:
        raise NotImplementedError

    def _edit_forms(self, token: str) -> tuple[str, str, str]:
        """Per-record edit forms prefilled with current values + version.

        A stale tab resubmitting old values is refused by version, and
        role/issue_area are labelled selects, not typed codes.
        """
        if self.lock.locked():
            return ("", "", "")
        esc = html.escape
        try:
            staff = self.store.conn.execute(
                "SELECT id, name, role, languages, capacity FROM staff"
                " WHERE active = 1 ORDER BY id LIMIT 50"
            ).fetchall()
            interps = self.store.conn.execute(
                "SELECT id, name, languages, modes FROM interpreters"
                " WHERE active = 1 ORDER BY id LIMIT 50"
            ).fetchall()
            open_intakes = self.store.conn.execute(
                "SELECT id, summary, issue_area, received_on FROM intakes"
                " WHERE status IN ('new','screening','conflict_pending')"
                " ORDER BY id LIMIT 50"
            ).fetchall()
        except sqlite3.Error:
            return ("", "", "")
        roles = (
            "attorney",
            "paralegal",
            "intake_worker",
            "supervisor",
            "coordinator",
            "interpreter",
        )
        areas = ("housing", "immigration", "family", "benefits", "employment", "consumer", "other")
        staff_forms = (
            "".join(
                f'<form method="post" action="/edit-staff">'
                f'<input type="hidden" name="token" value="{token}">'
                f'<input type="hidden" name="staff_id" value="{r[0]}">'
                f'<input type="hidden" name="staff_version" '
                f'value="{self._version(tuple(r))}">'
                f'<label>Staff {r[0]} Name <input name="name" '
                f'value="{esc(str(r[1]), quote=True)}" required></label>'
                f'<label>Role <select name="role">'
                + "".join(
                    f'<option value="{role}"{" selected" if role == r[2] else ""}>{role}</option>'
                    for role in roles
                )
                + f'</select></label><label>Languages ar,fr <input name="languages" '
                f'value="{esc(str(r[3]), quote=True)}" required></label>'
                f'<label>Capacity <input name="capacity" value="{r[4]}"></label>'
                f"<button>Edit staff {r[0]}</button></form>"
                for r in staff
            )
            or "<p>No staff yet</p>"
        )
        interp_forms = (
            "".join(
                f'<form method="post" action="/edit-interpreter">'
                f'<input type="hidden" name="token" value="{token}">'
                f'<input type="hidden" name="interpreter_id" value="{r[0]}">'
                f'<input type="hidden" name="interpreter_version" '
                f'value="{self._version(tuple(r))}">'
                f'<label>Interpreter {r[0]} Name <input name="name" '
                f'value="{esc(str(r[1]), quote=True)}" required></label>'
                f'<label>Languages ar,pl <input name="languages" '
                f'value="{esc(str(r[2]), quote=True)}" required></label>'
                f'<label>Ways <input name="modes" '
                f'value="{esc(str(r[3]), quote=True)}"></label>'
                f"<button>Edit interpreter {r[0]}</button></form>"
                for r in interps
            )
            or "<p>No interpreters yet</p>"
        )
        intake_forms = (
            "".join(
                f'<form method="post" action="/edit-intake">'
                f'<input type="hidden" name="token" value="{token}">'
                f'<input type="hidden" name="intake_id" value="{r[0]}">'
                f'<input type="hidden" name="intake_version" '
                f'value="{self._version(tuple(r))}">'
                f'<label>Request {r[0]} Summary <input name="summary" '
                f'value="{esc(str(r[1]), quote=True)}" required></label>'
                f'<label>Issue area <select name="issue_area">'
                + "".join(
                    f'<option value="{area}"{" selected" if area == r[2] else ""}>{area}</option>'
                    for area in areas
                )
                + f"</select></label><label>Date received "
                f'<input name="received_on" value="{esc(str(r[3]), quote=True)}" '
                f"required></label>"
                f"<button>Edit request {r[0]}</button></form>"
                for r in open_intakes
            )
            or "<p>No open requests yet</p>"
        )
        return staff_forms, interp_forms, intake_forms

    def _page(self, message: str = "") -> str:
        if self.lock.locked():
            # An import is running in another tab; answer now instead of
            # freezing behind it, and say so plainly.
            matters_open = "import running"
            summary_sentence = ""
        else:
            summary = reports.summary(self.store, clinic_timezone=_clinic_timezone(self))
            matters_open = summary["matters_by_status"].get("open", 0)
            overdue = summary["deadlines_overdue"]
            scheduled = summary["appointments_scheduled"]
            documents = summary["documents_outstanding"]
            referrals = summary["referrals_open"]
            summary_sentence = (
                f'<p class="summary-sentence">You have '
                f'<a href="#matter">{matters_open} open cases</a>, '
                f'<a href="#today">{overdue} overdue deadlines</a> and '
                f'<a href="#today">{scheduled} booked appointments</a>, '
                f'<a href="#matter">{documents} documents still needed</a>, and '
                f'<a href="#waitlist">{referrals} open referrals</a>. '
                f'End the day in <a href="#end-day">end of day</a>.</p>'
            )
        token = html.escape(self.token)
        try:
            cur = self.choices()
            cv = {
                k: getattr(cur, k)
                for k in (
                    "eligibility_base_cents",
                    "eligibility_per_person_cents",
                    "eligibility_borderline_percent",
                    "staff_capacity",
                    "receipt_threshold_cents",
                    "supervisor_threshold_cents",
                    "small_cell_threshold",
                    "attention_within_days",
                )
            }
        except (CasebridgeError, OSError, ValueError, KeyError):
            cv = {}
            cur = None
        cur_currency = html.escape(getattr(cur, "clinic_currency", "") or "", quote=True)
        cur_timezone = html.escape(getattr(cur, "clinic_timezone", "") or "", quote=True)
        preview_match = re.search(r"preview_id=([\w-]+)", message)
        apply_form = (
            f'<form method="post" action="/import-apply" onsubmit="showBusy()">'
            f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="preview_id" '
            f'value="{preview_match.group(1)}">'
            "<button>Apply this preview</button></form>"
            if preview_match and preview_match.group(1) in self.preview
            else "<p>The Apply button appears after a preview in this tab</p>"
        )
        edit_forms = self._edit_forms(token)
        try:
            staff_rows = self.store.conn.execute(
                "SELECT id, name, role FROM staff WHERE active = 1 ORDER BY id"
            ).fetchall()
        except sqlite3.Error:
            staff_rows = []
        actor_options = (
            "".join(
                f'<option value="{r[0]}"'
                f"{' selected' if r[0] == self.actor_staff_id else ''}>"
                f"{html.escape(str(r[1]))} ({html.escape(str(r[2]))})</option>"
                for r in staff_rows
            )
            or '<option value="">No staff yet</option>'
        )
        try:
            backup_files = sorted(
                (
                    f.name
                    for f in Path(self.store.path).parent.glob("backup*.json")
                    if not f.is_symlink()
                ),
                reverse=True,
            )
        except OSError:
            backup_files = []
        backup_options = '<option value="">Latest (backup.json)</option>' + "".join(
            f'<option value="{html.escape(name, quote=True)}">{html.escape(name)}</option>'
            for name in backup_files
        )
        try:
            # No cap: the picker search filters these options in the
            # page, so capping the list would silently hide every
            # client past the cap from search and selection alike.
            person_rows = self.store.conn.execute(
                "SELECT id, full_name FROM persons ORDER BY full_name, id"
            ).fetchall()
            matter_rows = self.store.conn.execute(
                "SELECT m.id, m.title, m.status, p.full_name FROM matters m"
                " JOIN persons p ON p.id = m.person_id"
                " ORDER BY (m.status = 'closed'), m.id LIMIT 1000"
            ).fetchall()
        except sqlite3.Error:
            person_rows, matter_rows = [], []
        person_options = "".join(
            f'<option value="{r[0]}">{html.escape(str(r[1]))} (#{r[0]})</option>'
            for r in person_rows
        )
        matter_options = "".join(
            f'<option value="{r[0]}">{html.escape(str(r[1]))} — '
            f"{html.escape(str(r[3]))} ({html.escape(str(r[2]))}) (#{r[0]})</option>"
            for r in matter_rows
        )
        ctx = {
            "person_options": person_options,
            "matter_options": matter_options,
            "token": token,
            "message": message,
            "matters_open": matters_open,
            "cv": cv,
            "cur_currency": cur_currency,
            "cur_timezone": cur_timezone,
            "apply_form": apply_form,
            "edit_forms": edit_forms,
            "actor_options": actor_options,
            "backup_options": backup_options,
        }

        def section(name: str, body: str) -> str:
            return f'<section data-section="{name}">{body}</section>'

        later = "".join(
            [
                section("intake", page_intake(self, ctx)),
                section("matter", page_matter(self, ctx)),
                section("expense", page_expense(self, ctx)),
                section("end-day", page_end_day(self, ctx)),
                section("edit", page_edit(self, ctx)),
            ]
        )
        return _a11y_page(
            "".join(
                [
                    page_header(self, ctx),
                    page_print(self, ctx),
                    section("actor", page_actor(self, ctx)),
                    summary_sentence,
                    section("today", page_today(self, ctx)),
                    section("retention", page_retention(self, ctx)),
                    section("waitlist", page_waitlist(self, ctx)),
                    section("funding", page_funding(self, ctx)),
                    section("premises", page_premises(self, ctx)),
                    section("audit", page_audit(self, ctx)),
                    section("choices", page_choices(self, ctx)),
                    section("staff", page_staff(self, ctx)),
                    section("search", page_search(self, ctx)),
                    section("import", page_import(self, ctx)),
                    "<details><summary>Later steps: request, case, payment, end of day "
                    "(open when needed)</summary>",
                    later,
                    "</details>",
                    page_tail(self, ctx),
                ]
            ),
            message,
            currency=str(getattr(cur, "clinic_currency", "") or ""),
        )

    def _clinic_datetime(self, raw: str, field: str) -> tuple[str, str]:
        """datetime-local wall time in the clinic's chosen IANA zone.

        Offset-aware input passes through. A wall time that does not
        exist (spring-forward gap) is refused by name; an ambiguous
        fall-back time uses the earlier offset and says so.
        """

        text = (raw or "").strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            raise CasebridgeError(
                f"{field} must be a date and time like 2027-01-07T10:00"
            ) from None
        if parsed.tzinfo is not None:
            return parsed.isoformat(), ""
        tz_name = self.choices().clinic_timezone
        if not tz_name:
            raise CasebridgeError(
                f"{field}: choose the clinic timezone first "
                "(clinic_timezone in clinic choices, IANA name like "
                "Africa/Cairo) so wall times are not guessed"
            )
        zone = ZoneInfo(tz_name)
        aware = parsed.replace(tzinfo=zone)
        roundtrip = aware.astimezone(timezone.utc).astimezone(zone)
        if roundtrip.replace(tzinfo=None) != parsed:
            raise CasebridgeError(
                f"{field} {text} is a nonexistent local time in "
                f"{tz_name} (spring-forward gap); choose another time"
            )
        other = parsed.replace(tzinfo=zone, fold=1)
        note = ""
        if other.utcoffset() != aware.utcoffset():
            note = f"ambiguous local time in {tz_name}; earlier offset {aware.strftime('%z')} used"
        return aware.isoformat(), note
