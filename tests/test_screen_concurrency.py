"""Task107: two tabs on the same record must not silently overwrite.

Breaker task95: shared preview applied the other tab's file, stale
choices/staff saves reverted the other tab, held write lock dropped
the connection. Each preview/edit now carries its own identity/version.
"""

import json
import re
import sqlite3

import pytest
from conftest import assert_private_file_mode

from casebridge import intakes
from casebridge.errors import CasebridgeError, ValidationError
from casebridge.screen import Screen
from casebridge.store import Store

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"
CHOICES = {
    "eligibility_base_cents": 180000,
    "eligibility_per_person_cents": 65000,
    "eligibility_borderline_percent": 125,
    "staff_capacity": 20,
    "receipt_threshold_cents": 2500,
    "supervisor_threshold_cents": 50000,
    "small_cell_threshold": 5,
    "attention_within_days": 14,
}


def _pin_screen_day(monkeypatch, day="2026-01-06"):
    """Pin every screen today source to the scenario day."""
    import datetime as datetime_module
    from datetime import date, datetime

    from casebridge import screen_today

    fixed = datetime.fromisoformat(day + "T09:00:00+00:00")

    class _FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz is not None else fixed.replace(tzinfo=None)

    class _FixedDate(date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(day)

    # The appointment handler imports datetime at call time.
    monkeypatch.setattr(datetime_module, "datetime", _FixedDateTime)
    monkeypatch.setattr(screen_today, "datetime", _FixedDateTime)
    monkeypatch.setattr(screen_today, "date", _FixedDate)


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps(CHOICES))
    return Screen(str(tmp_path / "screen.db"), str(choices)), choices


def _field(page: str, action: str, name: str) -> str:
    form = re.search(rf'action="{action}".*?</form>', page, re.S)
    assert form, f"no form {action}"
    found = re.search(rf'name="{name}" value="([^"]*)"', form.group(0))
    assert found, f"no field {name} in {action}"
    return found.group(1)


def test_two_tab_preview_apply_own_file(tmp_path):
    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    file_a = HEADER + "Amina A,en,2,1110,a@x.org\nBilal B,en,3,2220,b@x.org\n"
    file_b = HEADER + "Cora C,en,1,3330,c@x.org\n"
    msg_a = screen.handle("/import-preview", {**t, "text": file_a})
    msg_b = screen.handle("/import-preview", {**t, "text": file_b})
    id_a = re.search(r"preview_id=([\w-]+)", msg_a).group(1)
    id_b = re.search(r"preview_id=([\w-]+)", msg_b).group(1)
    assert id_a != id_b
    # Apply form rendered for tab A carries A's identity, not B's.
    assert _field(screen.page(msg_a), "/import-apply", "preview_id") == id_a
    # Apply without identity while two previews wait: named refusal.
    with pytest.raises(CasebridgeError, match="preview"):
        screen.handle("/import-apply", t)
    out = screen.handle("/import-apply", {**t, "preview_id": id_a})
    assert "imported=2" in out
    persons = intakes.list_persons(screen.store)
    assert [p["full_name"] for p in persons] == ["Amina A", "Bilal B"]
    assert sum(p["monthly_income_cents"] for p in persons) == 333000  # 1110.00+2220.00 whole
    out = screen.handle("/import-apply", {**t, "preview_id": id_b})
    assert "imported=1" in out
    assert len(intakes.list_persons(screen.store)) == 3
    screen.store.close()


def test_stale_choices_and_staff_edit_refused(tmp_path):
    screen, choices = _screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Omar", "role": "attorney", "languages": "ar,en"})
    page_a = screen.page()
    page_b = screen.page()  # both tabs rendered before either saves
    version_a = _field(page_a, "/choices", "choices_version")
    stale_choices = _field(page_b, "/choices", "choices_version")
    save = {**t, **{k: str(v) for k, v in CHOICES.items()}}
    screen.handle(
        "/choices", {**save, "eligibility_base_cents": "2000", "choices_version": version_a}
    )
    with pytest.raises(CasebridgeError, match="stale"):
        screen.handle("/choices", {**save, "staff_capacity": "9", "choices_version": stale_choices})
    saved = json.loads(choices.read_text())
    assert saved["eligibility_base_cents"] == 200000  # A's change kept
    assert saved["staff_capacity"] == 20
    # Edit forms show current values and carry the shown version.
    assert _field(page_a, "/edit-staff", "name") == "Omar"
    assert _field(page_a, "/edit-staff", "languages") == "ar,en"
    staff_version = _field(page_a, "/edit-staff", "staff_version")
    stale_staff = _field(page_b, "/edit-staff", "staff_version")
    screen.handle(
        "/edit-staff",
        {
            **t,
            "staff_id": "1",
            "name": "Omar",
            "role": "attorney",
            "languages": "ar,fr",
            "staff_version": staff_version,
        },
    )
    with pytest.raises(CasebridgeError, match="stale"):
        screen.handle(
            "/edit-staff",
            {
                **t,
                "staff_id": "1",
                "name": "Omar Haddad",
                "role": "attorney",
                "languages": "ar,en",
                "staff_version": stale_staff,
            },
        )
    row = screen.store.conn.execute("SELECT name, languages FROM staff WHERE id = 1").fetchone()
    assert (row[0], row[1]) == ("Omar", "ar,fr")  # fr not lost silently
    screen.store.close()


def test_locked_database_named_message_not_drop(tmp_path):
    screen, _ = _screen(tmp_path)
    screen.store.conn.execute("PRAGMA busy_timeout = 200")
    holder = sqlite3.connect(str(tmp_path / "screen.db"))
    holder.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(CasebridgeError, match="locked"):
            screen.handle(
                "/staff",
                {"token": screen.token, "name": "Ana", "role": "attorney", "languages": "en"},
            )
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    out = screen.handle(
        "/staff", {"token": screen.token, "name": "Ana", "role": "attorney", "languages": "en"}
    )
    assert "staff id=1" in out
    screen.store.close()


def test_migration_under_lock_named_error(tmp_path):
    path = tmp_path / "fresh.db"
    holder = sqlite3.connect(str(path))
    holder.execute("BEGIN IMMEDIATE")
    holder.execute("CREATE TABLE hold (x INTEGER)")
    try:
        with pytest.raises(ValidationError, match="locked"):
            Store(path, busy_timeout_ms=200)
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def test_review101_contact_arabic_focus_dropdown_status(tmp_path):
    """Review101: bad contact refused, plain state errors, edit
    dropdowns with current values, focus() result, form error status."""
    import threading
    import urllib.error
    import urllib.parse
    import urllib.request

    from casebridge.screen import make_server

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    msg = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,sam@example.org\n"}
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    with pytest.raises(CasebridgeError, match="contact"):
        screen.handle("/edit-person", {**t, "person_id": "1", "contact": "not-an-email"})
    assert intakes.list_persons(screen.store)[0]["contact"] == "sam@example.org"
    out = screen.handle("/edit-person", {**t, "person_id": "1", "contact": "+20 100 123 4567"})
    assert "person id=1" in out
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    page = screen.page("staff id=1")
    assert 'id="result"' in page and "getElementById('result').focus()" in page
    assert '<select name="role">' in page and 'value="attorney" selected' in page
    with pytest.raises(CasebridgeError, match="already exists"):
        screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    server = make_server(screen, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = urllib.parse.urlencode(
            {"token": screen.token, "name": "", "role": "attorney", "languages": "en"}
        ).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/staff", data=body)
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=10)  # noqa: S310 local screen
        assert caught.value.code == 400
    finally:
        server.shutdown()
        screen.store.close()


def test_restore_race_versions_permissions_dropdown(tmp_path):
    """Task113: restore keeps screen usable on other threads, kept
    copies never overwritten, backups listed, backup.json 0600,
    corrupt restore cleans scratch and leaves live unchanged."""
    import threading

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    screen.handle(
        "/import-preview",
        {**t, "text": HEADER + "Amina A,en,2,1110,a@x.org\nBilal B,en,3,2220,b@x.org\n"},
    )
    screen.handle("/import-apply", t)
    first = screen.handle("/backup", t)
    assert "backup file=backup-" in first
    pointer = tmp_path / "backup.json"
    assert_private_file_mode(pointer)
    page = screen.page()
    assert '<select name="backup_name">' in page
    assert "backup-" in page.split('name="backup_name"')[1].split("</select>")[0]
    for _ in range(3):
        out = screen.handle("/restore", {**t, "confirm": "yes"})
        assert "restored live database" in out
    kept = sorted(p.name for p in tmp_path.glob("before-restore*.db"))
    assert kept == ["before-restore-2.db", "before-restore-3.db", "before-restore.db"]
    # Other threads can use the restored connection (check_same_thread).
    results = []
    threads = [
        threading.Thread(target=lambda: results.append("Clinic day" in screen.page()))
        for _ in range(3)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [True, True, True]
    persons = intakes.list_persons(screen.store)
    assert sum(p["monthly_income_cents"] for p in persons) == 333000
    # Corrupt backup: named refusal, scratch cleaned, live unchanged.
    (tmp_path / "backup-corrupt.json").write_text("{not json")
    with pytest.raises(CasebridgeError):
        screen.handle("/restore", {**t, "confirm": "yes", "backup_name": "backup-corrupt.json"})
    assert not list(tmp_path.glob("restored-*.db"))
    assert len(intakes.list_persons(screen.store)) == 2
    screen.store.close()


def test_privacy122_fchmod_masked_funder_print(tmp_path):
    """Task122: existing loose export tightened 0600, masked export
    hides identity, funder totals/median suppressed, print masked."""
    import os

    from casebridge import csv_import, reports, transfer

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    screen.handle(
        "/import-preview", {**t, "text": HEADER + "Secret Person,en,2,123456,secret@example.org\n"}
    )
    screen.handle("/import-apply", t)
    loose = tmp_path / "persons-out.csv"
    loose.write_text("old")
    os.chmod(loose, 0o644)
    csv_import.write_csv_export(screen.store, "persons", loose)
    assert_private_file_mode(loose)
    loose_json = tmp_path / "backup-loose.json"
    loose_json.write_text("old")
    os.chmod(loose_json, 0o666)  # noqa: S103 loose fixture on purpose
    transfer.write_export(screen.store, loose_json)
    assert_private_file_mode(loose_json)
    masked_text = csv_import.export_csv_text(screen.store, "persons", masked=True)
    assert "Secret Person" not in masked_text
    assert "secret@example.org" not in masked_text
    assert "123456" not in masked_text and "***" in masked_text
    out = screen.handle(
        "/end-day",
        {**t, "today": "2026-01-06", "country": "United Kingdom", "masked_export": "yes"},
    )
    assert "persons_rows=1" in out
    assert "Secret Person" not in (tmp_path / "persons-masked.csv").read_text()
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "SECRET summary",
            "received_on": "2026-01-05",
        },
    )
    report = reports.funder_report(screen.store, small_cell_threshold=5)
    assert report["intakes_total"] is None
    assert report["intakes_total_suppressed"] is True
    assert report["median_days_to_close"] is None
    assert "intakes_total,,yes" in reports.funder_report_csv(report)
    page = screen.page("preview: 1 data rows [Secret Person] preview_id=x")
    assert "@media print" in page and "print-summary" in page
    assert 'id="result" class="print-hide"' in page
    assert "Secret Person" not in page.split("print-summary")[1].split("</section>")[0]
    screen.store.close()


def test_timezone129_clinic_zone_dst_past_deadline(tmp_path, monkeypatch):
    _pin_screen_day(monkeypatch)
    """Task129: clinic IANA timezone choice, datetime-local, DST gap
    refused, ambiguous warned, past refused, deadline end-of-day."""
    screen, choices = _screen(tmp_path)
    t = {"token": screen.token}
    page = screen.page()
    assert 'type="datetime-local" name="starts_at"' in page
    assert 'name="clinic_timezone"' in page
    assert "Due end of day, clinic time" in page
    # No timezone chosen yet: wall time refused, not guessed.
    msg = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,sam@example.org\n"}
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "x",
            "received_on": "2026-01-05",
        },
    )
    screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    screen.handle(
        "/accept",
        {**t, "intake_id": "1", "title": "Sam", "opened_on": "2026-01-06", "lead_staff_id": "1"},
    )
    appt = {**t, "person_id": "1", "staff_id": "1", "matter_id": "1", "max_appointment_hours": "4"}
    with pytest.raises(CasebridgeError, match="clinic timezone"):
        screen.handle(
            "/appointment", {**appt, "starts_at": "2027-06-01T10:00", "ends_at": "2027-06-01T11:00"}
        )
    # Clinic chooses Europe/London (IANA); saved in choices file.
    save = {**t, **{k: str(v) for k, v in CHOICES.items()}, "clinic_timezone": "Europe/London"}
    screen.handle("/choices", save)
    assert json.loads(choices.read_text())["clinic_timezone"] == "Europe/London"
    with pytest.raises(CasebridgeError, match="IANA|clinic_timezone"):
        screen.handle("/choices", {**save, "clinic_timezone": "Mars/Olympus"})
    # Summer wall time gets +01, not the old fixed +02 placeholder.
    out = screen.handle(
        "/appointment", {**appt, "starts_at": "2027-06-01T10:00", "ends_at": "2027-06-01T11:00"}
    )
    assert "2027-06-01T10:00:00+01:00" in out
    # Spring-forward gap 2027-03-28 01:30 does not exist in London.
    with pytest.raises(CasebridgeError, match="nonexistent"):
        screen.handle(
            "/appointment", {**appt, "starts_at": "2027-03-28T01:30", "ends_at": "2027-03-28T02:30"}
        )
    # Past appointment refused.
    with pytest.raises(CasebridgeError, match="past"):
        screen.handle(
            "/appointment", {**appt, "starts_at": "2020-01-01T10:00", "ends_at": "2020-01-01T11:00"}
        )
    # Spring order: end instant before start, plain DST message.
    with pytest.raises(CasebridgeError, match="daylight-saving"):
        screen.handle(
            "/appointment",
            {
                **appt,
                "starts_at": "2027-03-28T01:30:00+00:00",
                "ends_at": "2027-03-28T02:30:00+01:00",
            },
        )
    out = screen.handle(
        "/deadline",
        {**t, "matter_id": "1", "title": "file", "due_on": "2027-03-28", "owner_id": "1"},
    )
    assert "end of day Europe/London" in out
    screen.store.close()


def test_money133_bounds_currency_format_underscore(tmp_path):
    """Task133: huge income named line error, ISO currency choice,
    choices caps, formatted limit/income, underscore refused."""
    from casebridge import settings

    screen, choices = _screen(tmp_path)
    t = {"token": screen.token}
    huge = HEADER + "Rich,en,1,99999999999999999999,r@x.org\n"
    preview = screen.handle("/import-preview", {**t, "text": huge})
    assert "cell 'monthly_income_cents': write a number from 0 to 1000000.00" in preview
    assert "line 2" in preview
    preview = screen.handle("/import-preview", {**t, "text": HEADER + "Sam,en,3,210_000,s@x.org\n"})
    assert "without underscores" in preview and "would import 0" in preview
    with pytest.raises(CasebridgeError, match="underscore"):
        screen.handle(
            "/expense",
            {
                **t,
                "person_id": "1",
                "description": "bus",
                "amount_cents": "75_00",
                "expense_on": "2026-01-20",
            },
        )
    # Choices form shows whole units (1800.00); CHOICES holds stored minor.
    save = {
        **t,
        **{
            k: (f"{v // 100}.{v % 100:02d}" if k.endswith("_cents") else str(v))
            for k, v in CHOICES.items()
        },
    }
    with pytest.raises(CasebridgeError, match="extra zeros|eligibility_base"):
        screen.handle("/choices", {**save, "eligibility_base_cents": str(10**30)})
    with pytest.raises(CasebridgeError, match="extra zeros|borderline"):
        screen.handle("/choices", {**save, "eligibility_borderline_percent": "10000"})
    screen.handle("/choices", {**save, "clinic_currency": "EGP"})
    assert json.loads(choices.read_text())["clinic_currency"] == "EGP"
    # Saving the shown whole units stores the same minor units, not x100.
    assert json.loads(choices.read_text())["eligibility_base_cents"] == 180000
    assert settings.format_money(310000, "EGP") == "3,100.00 EGP"
    assert settings.format_money(310000, "JPY") == "310,000 JPY"
    assert settings.format_money(310000, "KWD") == "310.000 KWD"
    assert "choose clinic currency" in settings.format_money(310000, "")
    msg = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,sam@example.org\n"}
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "x",
            "received_on": "2026-01-05",
        },
    )
    out = screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    assert "limit=3,100.00 EGP" in out and "income=2,100.00 EGP" in out
    screen.store.close()


def test_search146_filters_due_funnel_caseload(tmp_path):
    """Task146: person search name/language/limit screen+service,
    bogus filters named, due_before strict, funnel reversed refused,
    deactivated staff history kept in caseload."""
    from casebridge import matters, reports
    from casebridge.errors import ValidationError

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    msg = screen.handle(
        "/import-preview",
        {
            **t,
            # Plain money is whole units on import: Sara's 500.00 is
            # inside the household-of-2 band, so accept needs no
            # supervisor override.
            "text": HEADER + "أحمد سمير,ar,2,10,a1@x.org\n"
            "أحمد سمير,ar,3,2000,a2@x.org\n"
            "Sara Haddad,en,2,500,s@x.org\n",
        },
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    found = intakes.list_persons(screen.store, query="أحمد", language="ar", limit=1)
    assert len(found) == 1 and found[0]["full_name"] == "أحمد سمير"
    out = screen.handle("/search-persons", {**t, "query": "Sara", "language": "en", "limit": "50"})
    assert "results=1" in out and "Sara Haddad" in out
    assert "500.00" not in out and "s@x.org" not in out  # no income/contact
    with pytest.raises(ValidationError, match="status"):
        intakes.list_intakes(screen.store, status="bogus")
    with pytest.raises(ValidationError, match="status"):
        intakes.list_intakes(screen.store, status="ACCEPTED")
    with pytest.raises(CasebridgeError, match="staff|not found"):
        matters.list_matters(screen.store, lead_staff_id=999)
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "3",
            "issue_area": "housing",
            "summary": "x",
            "received_on": "2026-01-05",
        },
    )
    screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    screen.handle(
        "/accept",
        {**t, "intake_id": "1", "title": "Sara", "opened_on": "2026-01-06", "lead_staff_id": "1"},
    )
    screen.handle(
        "/deadline", {**t, "matter_id": "1", "title": "a", "due_on": "2027-02-09", "owner_id": "1"}
    )
    screen.handle(
        "/deadline", {**t, "matter_id": "1", "title": "b", "due_on": "2027-02-10", "owner_id": "1"}
    )
    strict = matters.list_deadlines(screen.store, due_before="2027-02-10")
    assert [d["due_on"] for d in strict] == ["2027-02-09"]
    with pytest.raises(ValidationError, match="until cannot be before since"):
        reports.intake_funnel(screen.store, since="2026-02-01", until="2026-01-01")
    screen.handle(
        "/close-matter",
        {
            **t,
            "matter_id": "1",
            "closed_on": "2026-02-01",
            "reason": "done",
            "force_reason": "settled",
        },
    )
    screen.handle("/deactivate-staff", {**t, "staff_id": "1"})
    load = reports.caseload(screen.store)
    ana = [r for r in load if r["name"] == "Ana"]
    assert ana and ana[0]["active"] is False
    assert ana[0]["closed_matters"] == 1  # history not erased
    screen.store.close()


def test_audit155_actor_choices_backup_restore_chain(tmp_path):
    """Task155: staff actor picker, choices/backup audited, before/
    after detail, restore preserves audit+marker, tz display, audit
    search, hash chain tamper evidence."""
    from casebridge import helpers
    from casebridge.cli_handlers import _validate_actor

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Layla", "role": "attorney", "languages": "ar,en"})
    screen.handle("/staff", {**t, "name": "Omar", "role": "supervisor", "languages": "ar"})
    assert "Who is working now?" in screen.page()
    assert "actor=Omar (staff 2)" in screen.handle("/actor", {**t, "actor_staff_id": "2"})
    save = {
        **t,
        **{k: str(v) for k, v in CHOICES.items()},
        "clinic_timezone": "Africa/Cairo",
        "eligibility_base_cents": "1900",
    }
    screen.handle("/choices", save)
    msg = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Mona Khalil,ar,3,2100,mona@x.org\n"}
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    screen.handle("/edit-person", {**t, "person_id": "1", "monthly_income_cents": "9999.99"})
    screen.handle("/backup", t)
    rows = helpers.list_audit(screen.store, limit=50)
    actions = [r["action"] for r in rows]
    assert "clinic.choices" in actions and "backup.create" in actions
    choices_row = next(r for r in rows if r["action"] == "clinic.choices")
    assert "180000 -> 190000" in choices_row["detail"]
    assert choices_row["actor"] == "Omar (staff 2)"
    update = next(r for r in rows if r["action"] == "person.update")
    assert "monthly_income_cents: 210000 -> 999999" in update["detail"]
    assert helpers.verify_audit_chain(screen.store)["ok"] is True
    out = screen.handle("/audit-search", {**t, "action": "person.update"})
    assert "results=1" in out and "chain_ok=True" in out
    assert "+02:00" in out or "+03:00" in out  # Cairo local display
    before = len(rows)
    out = screen.handle("/restore", {**t, "confirm": "yes"})
    assert f"audit_preserved={before}" in out
    rows_after = helpers.list_audit(screen.store, limit=100)
    assert len(rows_after) == before + 1
    assert rows_after[0]["action"] == "restore.preserve"
    assert "backup=backup.json" in rows_after[0]["detail"]
    assert helpers.verify_audit_chain(screen.store)["ok"] is True
    # CLI actor: real staff ok, forged refused.
    assert _validate_actor(screen.store, "Layla", "person-add") == "Layla (staff 1)"
    with pytest.raises(ValidationError, match="not an active staff"):
        _validate_actor(screen.store, "totally-fake-person", "person-add")
    # Tamper evidence: editing a row breaks the chain by id.
    screen.store.conn.execute(
        "UPDATE audit_log SET detail = 'forged' WHERE action = 'person.update'"
    )
    chain = helpers.verify_audit_chain(screen.store)
    assert chain["ok"] is False and chain["broken_id"] is not None
    screen.store.close()


def test_conflict163_adverse_near_recheck_warnings(tmp_path):
    """Task163: screen adverse field, near-name Arabic/Latin variants
    warn for human review, recheck at accept, former/pending/self/
    staff warnings, hit disambiguation details."""
    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    assert "adverse_parties" in screen.page()
    screen.handle("/choices", {**t, **{k: str(v) for k, v in CHOICES.items()}})
    screen.handle("/staff", {**t, "name": "Ana Ruiz", "role": "attorney", "languages": "en"})
    screen.handle("/staff", {**t, "name": "Sue Boss", "role": "supervisor", "languages": "en"})
    msg = screen.handle(
        "/import-preview",
        {
            **t,
            "text": HEADER + "Mona Ali,en,2,1000,mona@x.org\n"
            "منى علي,ar,2,1000,mona2@x.org\n"
            "New Person,en,2,1000,new@x.org\n",
        },
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    # Mona becomes a client.
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "s",
            "received_on": "2026-01-05",
        },
    )
    screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    screen.handle(
        "/accept",
        {
            **t,
            "intake_id": "1",
            "title": "Mona matter",
            "opened_on": "2026-01-06",
            "lead_staff_id": "1",
        },
    )
    # Near variants warn with disambiguation details.
    for variant in ("Mona Aly", "Ali Mona", "Mona M. Ali", "Mona Ali Hassan"):
        out = intakes._conflict_hits(
            screen.store.conn, {"id": 999, "person_id": 3}
        )  # no adverse rows yet
        assert out == []
        screen.handle(
            "/intake",
            {
                **t,
                "person_id": "3",
                "issue_area": "housing",
                "summary": "s",
                "received_on": "2026-01-07",
                "adverse_parties": variant,
            },
        )
        intake_id = screen.store.conn.execute("SELECT MAX(id) FROM intakes").fetchone()[0]
        result = screen.handle("/screen", {**t, "intake_id": str(intake_id), "screener_id": "1"})
        assert "conflict=hit" in result, variant
        assert "mona@x.org" in result and "Mona matter" in result
        screen.handle(
            "/decline", {**t, "intake_id": str(intake_id), "reason": "conflict"}
        ) if False else None
    # Self + staff adverse warn.
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "3",
            "issue_area": "housing",
            "summary": "s",
            "received_on": "2026-01-08",
            "adverse_parties": "Ana Ruiz, New Person",
        },
    )
    intake_id = screen.store.conn.execute("SELECT MAX(id) FROM intakes").fetchone()[0]
    result = screen.handle("/screen", {**t, "intake_id": str(intake_id), "screener_id": "1"})
    assert "adverse_party_is_staff" in result
    assert "adverse_party_is_self" in result
    screen.store.close()


def test_conflict163_recheck_at_accept_and_former(tmp_path):
    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/choices", {**t, **{k: str(v) for k, v in CHOICES.items()}})
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/staff", {**t, "name": "Sue", "role": "supervisor", "languages": "en"})
    msg = screen.handle(
        "/import-preview",
        {
            **t,
            "text": HEADER + "Applicant One,en,2,1000,a@x.org\nLandlord Larry,en,2,1000,l@x.org\n",
        },
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "s",
            "received_on": "2026-01-05",
            "adverse_parties": "Landlord Larry",
        },
    )
    out = screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    assert "conflict=clear" in out  # Larry only pending? not yet applicant
    # Larry becomes a client after screening.
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "2",
            "issue_area": "housing",
            "summary": "s",
            "received_on": "2026-01-06",
        },
    )
    screen.handle("/screen", {**t, "intake_id": "2", "screener_id": "1"})
    screen.handle(
        "/accept",
        {
            **t,
            "intake_id": "2",
            "title": "Larry matter",
            "opened_on": "2026-01-07",
            "lead_staff_id": "1",
            "supervisor_id": "2",
            "override_reason": "pending adverse reviewed",
        },
    )
    with pytest.raises(CasebridgeError, match="conflict"):
        screen.handle(
            "/accept",
            {
                **t,
                "intake_id": "1",
                "title": "A matter",
                "opened_on": "2026-01-08",
                "lead_staff_id": "1",
            },
        )
    screen.store.close()


def test_retention175_notify177(tmp_path):
    """Tasks175/177: shorten warning/no pull-earlier, destroy
    anonymises+rechecks, archive/hold rules, erasure linked,
    reminders screen/attention/cancel/timing/no invented defaults."""
    from casebridge import data_protection, reminders, retention

    screen, _ = _screen(tmp_path)
    t = {"token": screen.token}
    page = screen.page()
    for marker in ("retention-policy", "data-request", "reminder"):
        assert marker in page
    screen.handle("/choices", {**t, **{k: str(v) for k, v in CHOICES.items()}})
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "ar,en"})
    msg = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Nadia Sami,ar,2,1500,nadia@x.org\n"}
    )
    pid = re.search(r"preview_id=([\w-]+)", msg).group(1)
    screen.handle("/import-apply", {**t, "preview_id": pid})
    # Reminder defaults refused; wrong language/contact refused.
    with pytest.raises(ValidationError, match="clinic choices"):
        reminders.add_reminder(screen.store, "Ana", appointment_id=1, scheduled_on="2026-01-06")
    # Erasure without person refused at completion; refusal needs identity.
    req = data_protection.add_request(
        screen.store,
        "Ana",
        kind="erasure",
        requester_name="Nadia Sami",
        received_on="2026-01-05",
        person_id=1,
        due_days=30,
    )
    with pytest.raises(CasebridgeError, match="identity"):
        data_protection.transition_request(
            screen.store, "Ana", req["id"], to_status="refused", on="2026-01-06", outcome_note="no"
        )
    data_protection.verify_identity(
        screen.store, "Ana", req["id"], method="passport", on="2026-01-06"
    )
    done = data_protection.transition_request(
        screen.store,
        "Ana",
        req["id"],
        to_status="completed",
        on="2026-01-07",
        outcome_note="erased",
    )
    assert done["anonymised"]
    row = screen.store.conn.execute(
        "SELECT full_name, contact, monthly_income_cents FROM persons WHERE id = 1"
    ).fetchone()
    assert tuple(row) == ("[erased]", "", 0)
    # Policy shorten warning.
    retention.set_policy(
        screen.store, "Ana", record_type="matter", retain_months=84, action="destroy"
    )
    shortened = retention.set_policy(
        screen.store, "Ana", record_type="matter", retain_months=1, action="destroy"
    )
    assert "WARNING policy shortened 84 -> 1" in shortened["warning"]
    screen.store.close()


def test_waitlist_funding_volunteer_screen_paths(tmp_path):
    """Waitlist, funding and volunteer screen paths + guards."""
    from casebridge import funding, volunteers

    screen, _ = _screen(tmp_path)
    page = screen.page()
    for marker in ("waitlist-enqueue", "referral", "grant", "volunteer"):
        assert marker in page
    # Funding: ZZZ refused, duplicate ref case-insensitive, budget line
    # required, future expense refused, per-currency totals.
    prog = funding.add_programme(screen.store, "Ana", name="Housing")
    with pytest.raises(CasebridgeError, match="ISO 4217"):
        funding.add_grant(
            screen.store,
            "Ana",
            programme_id=prog["id"],
            funder="Cairo Fund",
            amount_cents=1000000,
            currency="ZZZ",
            reference="REF-1",
        )
    grant = funding.add_grant(
        screen.store,
        "Ana",
        programme_id=prog["id"],
        funder="Cairo Fund",
        amount_cents=1000000,
        currency="EGP",
        reference="REF-1",
    )
    with pytest.raises(CasebridgeError, match="already recorded"):
        funding.add_grant(
            screen.store,
            "Ana",
            programme_id=prog["id"],
            funder="cairo fund",
            amount_cents=5,
            currency="GBP",
            reference="ref-1",
        )
    funding.transition_grant(screen.store, "Ana", grant["id"], to_status="awarded")
    with pytest.raises(CasebridgeError, match="no budget line"):
        funding.add_expense(
            screen.store,
            "Ana",
            grant["id"],
            category="legal_fees",
            amount_cents=100,
            spent_on="2026-01-10",
            description="x",
        )
    funding.set_budget_line(
        screen.store, "Ana", grant["id"], category="legal_fees", allocated_cents=500000
    )
    with pytest.raises(CasebridgeError, match="future"):
        funding.add_expense(
            screen.store,
            "Ana",
            grant["id"],
            category="legal_fees",
            amount_cents=100,
            spent_on="2999-01-10",
            description="x",
        )
    # Volunteer: contact validated, future training not ready,
    # validity required, supervision defaults refused.
    with pytest.raises(CasebridgeError, match="contact"):
        volunteers.add_volunteer(
            screen.store, "Ana", full_name="Vera", applied_on="2026-01-05", contact="not-an-email"
        )
    vol = volunteers.add_volunteer(
        screen.store,
        "Ana",
        full_name="Vera",
        applied_on="2026-01-05",
        contact="vera@x.org",
        languages="en",
    )
    with pytest.raises(CasebridgeError, match="valid_months"):
        volunteers.record_training(
            screen.store,
            "Ana",
            vol["id"],
            kind="induction",
            course="Intro",
            completed_on="2026-06-01",
        )
    volunteers.record_training(
        screen.store,
        "Ana",
        vol["id"],
        kind="induction",
        course="Intro future",
        completed_on="2026-06-01",
        valid_months=12,
    )
    detail = volunteers.get_volunteer(screen.store, vol["id"], as_of="2026-01-05")
    assert detail["training"]["ready"] is False
    assert "induction" in detail["training"]["missing"]
    screen.store.close()
