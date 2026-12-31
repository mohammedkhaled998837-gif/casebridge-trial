"""Reviewer task-22 screen fixes: proof each error is gone."""

import re

import pytest

from casebridge import intakes
from casebridge.errors import CasebridgeError
from casebridge.screen import Screen

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"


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


def preview_id_of(preview):
    match = re.search(r"preview_id=([\w-]+)", preview)
    assert match, preview
    return match.group(1)


def make_screen(tmp_path, name="s.db"):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    return Screen(str(tmp_path / name), str(choices))


def test_cp1256_upload_bytes_and_mojibake_paste_rejected(clinic, tmp_path):
    screen = make_screen(tmp_path)
    arabic = HEADER + "منى علي,ar,2,1500,mona@example.org\n"
    raw = arabic.encode("windows-1256")
    # Pasted mojibake (cp1256 bytes as latin-1 chars) is rejected, not applied.
    with pytest.raises(CasebridgeError, match="upload"):
        screen.handle("/import-preview", {"token": screen.token, "text": raw.decode("latin-1")})
    # Paste already decoded by browser + encoding chosen: no double-encoding.
    preview = screen.handle(
        "/import-preview", {"token": screen.token, "text": arabic, "encoding": "windows-1256"}
    )
    assert "منى علي" in preview
    # File upload bytes with encoding choice imports the exact name.
    preview = screen.handle(
        "/import-preview", {"token": screen.token, "encoding": "windows-1256"}, file_bytes=raw
    )
    assert "منى علي" in preview
    assert "imported=1" in screen.handle(
        "/import-apply", {"token": screen.token, "preview_id": preview_id_of(preview)}
    )
    assert intakes.list_persons(screen.store)[0]["full_name"] == "منى علي"
    screen.store.close()


def test_payment_reachable_disbursement_and_expense(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/staff", {**t, "name": "Boss", "role": "supervisor", "languages": "en"})
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,sam@example.org\n"})
    screen.handle("/import-apply", t)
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
    out = screen.handle(
        "/disbursement",
        {
            **t,
            "matter_id": "1",
            "description": "fee",
            "amount_cents": "50",
            "requested_by_staff_id": "1",
            "incurred_on": "2026-01-10",
        },
    )
    assert "disbursement id=1" in out
    screen.handle(
        "/disbursement-decide",
        {
            **t,
            "disbursement_id": "1",
            "decision": "approved",
            "decided_by_staff_id": "2",
            "on": "2026-01-11",
        },
    )
    assert "status=paid" in screen.handle("/pay", {**t, "disbursement_id": "1", "on": "2026-01-12"})
    screen.handle(
        "/expense",
        {
            **t,
            "person_id": "1",
            "description": "bus",
            "amount_cents": "3",
            "expense_on": "2026-01-10",
            "receipt_ref": "r1",
        },
    )
    screen.handle(
        "/expense-decide",
        {
            **t,
            "claim_id": "1",
            "decision": "approved",
            "decided_by_staff_id": "2",
            "on": "2026-01-11",
        },
    )
    assert "status=paid" in screen.handle(
        "/expense-pay", {**t, "claim_id": "1", "on": "2026-01-12"}
    )
    screen.store.close()


def test_restore_needs_confirm_and_restores_live(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,s@x.org\n"})
    screen.handle("/import-apply", t)
    screen.handle("/backup", t)
    with pytest.raises(CasebridgeError, match="confirm"):
        screen.handle("/restore", t)
    out = screen.handle("/restore", {**t, "confirm": "yes"})
    assert "restored" in out and "live" in out
    assert len(intakes.list_persons(screen.store)) == 1
    screen.store.close()


def test_close_force_reason_and_preview_count_and_edit(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    page = screen.page()
    assert 'name="force_reason"' in page and 'action="/edit-person"' in page
    assert 'action="/import-apply"' not in page  # apply only after preview
    text = HEADER + "Sam Lee,en,3,2100,s@x.org\nSam Lee,en,3,2100,s@x.org\n"
    preview = screen.handle("/import-preview", {**t, "text": text})
    assert "preview: 2 data rows" in preview
    assert 'action="/import-apply"' in screen.page(preview)  # form rides preview tab
    screen.handle("/import-apply", {**t, "preview_id": preview_id_of(preview)})
    out = screen.handle(
        "/edit-person", {**t, "person_id": "1", "full_name": "Samuel Lee", "contact": "new@x.org"}
    )
    assert "Samuel Lee" in out
    assert intakes.list_persons(screen.store)[0]["full_name"] == "Samuel Lee"
    screen.store.close()


def test_choices_validated_before_write_no_poisoning(clinic, tmp_path):
    screen = make_screen(tmp_path)
    before = (tmp_path / "clinic-choices.json").read_text()
    bad = {
        "token": screen.token,
        "eligibility_base_cents": "1700",
        "eligibility_per_person_cents": "600",
        "eligibility_borderline_percent": "10",
        "staff_capacity": "12",
        "receipt_threshold_cents": "50",
        "supervisor_threshold_cents": "200",
        "small_cell_threshold": "5",
        "attention_within_days": "30",
    }
    with pytest.raises(CasebridgeError, match="borderline"):
        screen.handle("/choices", bad)
    assert (tmp_path / "clinic-choices.json").read_text() == before
    assert screen.choices().eligibility_borderline_percent >= 100
    assert "100" in screen.page()  # label hints the minimum
    screen.store.close()


def test_duplicate_staff_rejected_role_list(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    assert '<select name="role">' in screen.page()
    screen.handle("/staff", {**t, "name": "Nadia Haddad", "role": "attorney", "languages": "ar"})
    with pytest.raises(CasebridgeError, match="already"):
        screen.handle(
            "/staff", {**t, "name": " nadia haddad ", "role": "attorney", "languages": "ar"}
        )
    screen.store.close()


def test_date_logic_deadline_and_intake(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,s@x.org\n"})
    screen.handle("/import-apply", t)
    with pytest.raises(CasebridgeError, match="future"):
        screen.handle(
            "/intake",
            {
                **t,
                "person_id": "1",
                "issue_area": "housing",
                "summary": "x",
                "received_on": "2999-01-01",
            },
        )
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "x",
            "received_on": "2026-02-01",
        },
    )
    screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    screen.handle(
        "/accept",
        {**t, "intake_id": "1", "title": "Sam", "opened_on": "2026-02-03", "lead_staff_id": "1"},
    )
    with pytest.raises(CasebridgeError, match="opened"):
        screen.handle(
            "/deadline",
            {**t, "matter_id": "1", "title": "d", "due_on": "2026-01-01", "owner_id": "1"},
        )
    screen.store.close()


def test_month2_area_dropdown_rescreen_borderline_verify(clinic, tmp_path):
    screen = make_screen(tmp_path, "m2.db")
    t = {"token": screen.token}
    page = screen.page()
    assert '<select name="issue_area">' in page and 'action="/verify-document"' in page
    assert 'name="supervisor_id"' in page and 'name="override_reason"' in page
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/staff", {**t, "name": "Boss", "role": "supervisor", "languages": "en"})
    # borderline: limit 1800.00, income 2000 whole units within 125% borderline
    screen.handle("/import-preview", {**t, "text": HEADER + "Nour,en,1,2000,n@x.org\n"})
    screen.handle("/import-apply", t)
    screen.handle(
        "/intake",
        {
            **t,
            "person_id": "1",
            "issue_area": "housing",
            "summary": "x",
            "received_on": "2026-03-01",
        },
    )
    out = screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    assert "borderline" in out
    with pytest.raises(CasebridgeError, match="already screened"):
        screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    with pytest.raises(CasebridgeError, match="supervisor"):
        screen.handle(
            "/accept",
            {**t, "intake_id": "1", "title": "N", "opened_on": "2026-03-09", "lead_staff_id": "1"},
        )
    out = screen.handle(
        "/accept",
        {
            **t,
            "intake_id": "1",
            "title": "N",
            "opened_on": "2026-03-09",
            "lead_staff_id": "1",
            "supervisor_id": "2",
            "override_reason": "near limit",
        },
    )
    assert "matter id=1" in out
    screen.store.close()


def test_review37_five_defects(clinic, tmp_path):
    from casebridge.screen import _parse_form

    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    # 1 upload trailing hyphen preserved exactly
    body = (HEADER + "Hy Phen,en,1,1000,hyphen-\n").encode()
    raw = (
        b'--B\r\nContent-Disposition: form-data; name="token"\r\n\r\n'
        + screen.token.encode()
        + b'\r\n--B\r\nContent-Disposition: form-data; name="file"; filename="p.csv"\r\n'
        b"Content-Type: text/csv\r\n\r\n" + body + b"\r\n--B--\r\n"
    )
    form, file_bytes = _parse_form("multipart/form-data; boundary=B", raw)
    assert file_bytes == body
    screen.handle("/import-preview", form, file_bytes=file_bytes)
    screen.handle("/import-apply", t)
    assert intakes.list_persons(screen.store)[0]["contact"] == "hyphen-"
    # 2 pasted Renée is valid text, not mojibake
    preview = screen.handle(
        "/import-preview", {**t, "text": HEADER + "Renée Laurent,fr,2,1200,renee@example.org\n"}
    )
    assert "Renée Laurent" in preview and "fail 0" in preview
    # 3 all-empty row counted as failure with line
    preview = screen.handle(
        "/import-preview",
        {**t, "text": HEADER + "A B,en,1,1000,a@example.org\n,,\nC D,en,1,1000,c@example.org\n"},
    )
    assert "fail 1" in preview and "line 3" in preview
    # 4 interpreter role + languages format hint
    page = screen.page()
    assert 'value="interpreter"' in page and "ar,en" in page
    out = screen.handle("/staff", {**t, "name": "Ivy", "role": "interpreter", "languages": "ar,en"})
    assert "staff id=" in out
    # 5 current choices values shown; later forms collapsed until their step
    assert 'name="eligibility_base_cents" value="1800.00"' in page
    assert "<details>" in page
    screen.store.close()


def test_other_program46_utf16_xlsx_undefined_cp1256(clinic, tmp_path):
    from casebridge.import_files import decode_csv_bytes

    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    tsv = HEADER.replace(",", "\t") + "Utf Sixteen\ten\t2\t1000\tutf@example.org\n"
    preview = screen.handle("/import-preview", t, file_bytes=tsv.encode("utf-16"))
    assert "Utf Sixteen" in preview and "fail 0" in preview
    with pytest.raises(CasebridgeError, match="export.*CSV|CSV.*export"):
        decode_csv_bytes(b"PK\x03\x04" + b"\x00" * 50, "windows-1256")
    with pytest.raises(CasebridgeError, match="export.*CSV|CSV.*export"):
        decode_csv_bytes(b"PK\x03\x04" + b"\x00" * 50)
    bad = (HEADER + "Bad Byte,en,1,1000,bad@example.org\n").encode()[:-20] + b"\x81@example.org\n"
    with pytest.raises(CasebridgeError, match="0x81|undefined"):
        decode_csv_bytes(bad, "windows-1256")
    screen.store.close()


def test_task56_reject_note_interpreter_jose_blankline_utf16nobom(clinic, tmp_path, monkeypatch):
    _pin_screen_day(monkeypatch)
    from casebridge.import_files import decode_csv_bytes

    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/staff", {**t, "name": "Boss", "role": "supervisor", "languages": "en"})
    # Jose/Francois paste is legitimate Latin, not mojibake.
    text = HEADER + "José Núñez,es,2,1500,jose@example.org\n"
    text += "François Côté,fr,2,1500,fr@example.org\n"
    preview = screen.handle("/import-preview", {**t, "text": text})
    assert "José Núñez" in preview and "would import 2" in preview
    # Blank line inside: preview counts must sum (imported + failed = data rows).
    text2 = HEADER + "Sam Lee,en,3,2100,sam@example.org\n\nKim Park,en,2,1800,kim@example.org\n"
    preview2 = screen.handle("/import-preview", {**t, "text": text2})
    ok = "2 data rows" in preview2 and "would import 2, fail 0" in preview2
    ok = ok or ("3 data rows" in preview2 and "fail 1" in preview2)
    assert ok
    preview3 = screen.handle("/import-preview", {**t, "text": text})
    screen.handle("/import-apply", {**t, "preview_id": preview_id_of(preview3)})
    # Interpreter creation + booking for a client whose language staff lacks.
    out = screen.handle("/interpreter", {**t, "name": "Ivy", "languages": "es,fr"})
    assert "interpreter id=1" in out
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
        {**t, "intake_id": "1", "title": "Jose", "opened_on": "2026-01-06", "lead_staff_id": "1"},
    )
    out = screen.handle(
        "/appointment",
        {
            **t,
            "person_id": "1",
            "staff_id": "1",
            "matter_id": "1",
            "interpreter_id": "1",
            "max_appointment_hours": "4",
            "starts_at": "2027-01-07T10:00:00+02:00",
            "ends_at": "2027-01-07T11:00:00+02:00",
        },
    )
    assert "appointment id=1" in out
    # Expense reject with note, disbursement reject with note.
    screen.handle(
        "/expense",
        {
            **t,
            "person_id": "1",
            "description": "bus",
            "amount_cents": "99",
            "expense_on": "2026-01-20",
            "receipt_ref": "R-9",
        },
    )
    out = screen.handle(
        "/expense-decide",
        {
            **t,
            "claim_id": "1",
            "decision": "rejected",
            "decided_by_staff_id": "2",
            "on": "2026-01-21",
            "note": "no receipt",
        },
    )
    assert "status=rejected" in out
    screen.handle(
        "/disbursement",
        {
            **t,
            "matter_id": "1",
            "description": "fee",
            "amount_cents": "125",
            "requested_by_staff_id": "1",
            "incurred_on": "2026-01-10",
        },
    )
    out = screen.handle(
        "/disbursement-decide",
        {
            **t,
            "disbursement_id": "1",
            "decision": "rejected",
            "decided_by_staff_id": "2",
            "on": "2026-01-11",
            "note": "not needed",
        },
    )
    assert "status=rejected" in out
    # UTF-16LE without BOM (tab-separated) reads, not garbled header error.
    raw = "full_name\tlanguage\nSam Lee\ten\n".encode("utf-16-le")
    assert "Sam Lee" in decode_csv_bytes(raw)
    screen.store.close()


def test_task72_duplicate_preview_count_interpreter_and_language(clinic, tmp_path, monkeypatch):
    _pin_screen_day(monkeypatch)
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    text = HEADER + (
        "Sam Lee,en,3,2100,sam@example.org\n"
        "Kim Park,en,2,1800,kim@example.org\n"
        "Ana Ruiz,es,4,190000,ana@example.org\n"
    )
    screen.handle("/import-preview", {**t, "text": text})
    screen.handle("/import-apply", t)
    again = screen.handle("/import-preview", {**t, "text": text})
    assert "3 data rows" in again and "already applied" in again
    # interpreter_id must be a named field error, not raw ValueError text.
    with pytest.raises(CasebridgeError, match="interpreter_id"):
        screen.handle(
            "/appointment",
            {
                **t,
                "person_id": "1",
                "staff_id": "1",
                "matter_id": "1",
                "interpreter_id": "abc",
                "max_appointment_hours": "4",
                "starts_at": "2027-01-07T10:00:00+02:00",
                "ends_at": "2027-01-07T11:00:00+02:00",
            },
        )
    # Unassigned ISO 639-1 codes refused by name; real codes still pass.
    with pytest.raises(CasebridgeError, match="xx"):
        screen.handle("/interpreter", {**t, "name": "Bad", "languages": "xx,yy"})
    assert "interpreter id=" in screen.handle(
        "/interpreter", {**t, "name": "Ivy", "languages": "pl,en"}
    )
    # Page shows progress on submit; server is threaded.
    page = screen.page()
    assert "<progress" in page and "onsubmit" in page
    import inspect

    from casebridge import screen as screen_module

    assert "ThreadingHTTPServer" in inspect.getsource(screen_module.make_server)
    screen.store.close()


def test_task70_every_action_editable_or_reversible(clinic, tmp_path):
    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    h = lambda p, **f: screen.handle(p, {**t, **f})  # noqa: E731
    h("/staff", name="Mona", role="attorney", languages="ar")
    h("/staff", name="Boss", role="supervisor", languages="en")
    out = h(
        "/edit-staff",
        staff_id="1",
        name="Mona Adel",
        role="attorney",
        languages="ar,fr",
        capacity="",
    )
    assert "staff id=1" in out
    staff = {r["id"]: r for r in intakes.list_staff(screen.store)}
    assert staff[1]["languages"] == "ar,fr"
    h("/interpreter", name="Piotr", languages="pl")
    with pytest.raises(CasebridgeError, match="already exists"):
        h("/interpreter", name="Piotr", languages="ar,pl")
    h("/edit-interpreter", interpreter_id="1", name="Piotr", languages="ar,pl", modes="")
    assert intakes.list_interpreters(screen.store)[0]["languages"] == "ar,pl"
    text = HEADER + "Hana Samir,ar,3,9999.99,hana@example.org\n"
    h("/import-preview", text=text)
    h("/import-apply")
    # Name-only edit keeps contact; income/household/language correctable.
    h(
        "/edit-person",
        person_id="1",
        full_name="Hana S.",
        contact="",
        language="",
        household_size="",
        monthly_income_cents="",
    )
    person = intakes.list_persons(screen.store)[0]
    assert person["contact"] == "hana@example.org" and person["full_name"] == "Hana S."
    h(
        "/edit-person",
        person_id="1",
        full_name="",
        contact="",
        language="fr",
        household_size="4",
        monthly_income_cents="1999.99",
    )
    person = intakes.list_persons(screen.store)[0]
    assert (person["language"], person["household_size"], person["monthly_income_cents"]) == (
        "fr",
        4,
        199999,
    )
    with pytest.raises(CasebridgeError, match="person_id"):
        h("/edit-person", person_id="abc", full_name="X", contact="")
    h("/intake", person_id="1", issue_area="housing", summary="wrong", received_on="2026-08-03")
    h("/edit-intake", intake_id="1", summary="right", issue_area="family", received_on="2026-08-04")
    intake = intakes.get_intake(screen.store, 1)
    assert intake["summary"] == "right" and intake["issue_area"] == "family"
    h("/screen", intake_id="1", screener_id="1")
    h("/reset-screening", intake_id="1", reason="wrong screener")
    assert intakes.get_intake(screen.store, 1)["status"] == "new"
    h("/screen", intake_id="1", screener_id="1")
    h("/accept", intake_id="1", title="WRONG title", opened_on="2026-08-05", lead_staff_id="1")
    h("/edit-matter", matter_id="1", title="Right title", opened_on="2026-08-06", lead_staff_id="")
    from casebridge import matters

    assert matters.get_matter(screen.store, 1)["title"] == "Right title"
    h("/deadline", matter_id="1", title="File", due_on="2026-08-20", owner_id="1")
    h("/edit-deadline", deadline_id="1", title="File", due_on="2026-08-25", owner_id="")
    assert matters.list_deadlines(screen.store)[0]["due_on"] == "2026-08-25"
    h(
        "/cancel-deadline",
        deadline_id="1",
        reason="entered twice",
        on="2026-08-07",
        confirm_cancel="yes",
    )
    assert matters.list_deadlines(screen.store)[0]["status"] == "waived"
    doc_id = matters.get_matter(screen.store, 1)["documents"][0]["id"]
    h("/document", document_id=str(doc_id), received_on="2026-08-07")
    h("/verify-document", document_id=str(doc_id), verified_by="1")
    h(
        "/correct-document",
        document_id=str(doc_id),
        action="unverify",
        received_on="",
        verified_by="",
    )
    doc = matters.get_matter(screen.store, 1)["documents"][0]
    assert doc["status"] == "received" and not doc["verified_by"]
    h(
        "/correct-document",
        document_id=str(doc_id),
        action="correct",
        received_on="2026-08-08",
        verified_by="2",
    )
    doc = matters.get_matter(screen.store, 1)["documents"][0]
    assert doc["received_on"] == "2026-08-08"
    # Decisions and payments reverse, with reason, then can redo.
    h(
        "/expense",
        person_id="1",
        description="bus",
        amount_cents="7500",
        expense_on="2026-08-09",
        receipt_ref="R1",
    )
    h(
        "/expense-decide",
        claim_id="1",
        decision="rejected",
        decided_by_staff_id="2",
        on="2026-08-10",
        note="mistake",
    )
    h("/reverse-expense-decision", claim_id="1", reason="wrong claim", on="2026-08-10")
    h(
        "/expense-decide",
        claim_id="1",
        decision="approved",
        decided_by_staff_id="2",
        on="2026-08-10",
        note="",
    )
    h("/expense-pay", claim_id="1", on="2026-08-11")
    h("/reverse-expense-payment", claim_id="1", reason="paid twice in bank", on="2026-08-11")
    from casebridge import expense_claims

    assert expense_claims.list_expense_claims(screen.store)[0]["status"] == "approved"
    h(
        "/disbursement",
        matter_id="1",
        description="fee",
        amount_cents="48000",
        requested_by_staff_id="1",
        incurred_on="2026-08-09",
    )
    h(
        "/disbursement-decide",
        disbursement_id="1",
        decision="approved",
        decided_by_staff_id="2",
        on="2026-08-10",
        note="",
    )
    h("/pay", disbursement_id="1", on="2026-08-11")
    h("/reverse-disbursement-payment", disbursement_id="1", reason="wrong amount", on="2026-08-11")
    h("/reverse-disbursement-decision", disbursement_id="1", reason="recheck", on="2026-08-11")
    from casebridge import disbursements

    assert disbursements.list_disbursements(screen.store)[0]["status"] == "requested"
    # Close then reopen; backup versions never silently overwrite.
    h(
        "/close-matter",
        matter_id="1",
        closed_on="2026-08-12",
        reason="done",
        force_reason="docs pending",
    )
    h("/reopen-matter", matter_id="1", reason="closed by mistake")
    assert matters.get_matter(screen.store, 1)["status"] == "open"
    first = h("/backup")
    second = h("/backup")
    assert "backup-" in first and "backup-" in second and first != second
    h("/intake", person_id="1", issue_area="housing", summary="new open", received_on="2026-01-05")
    page = screen.page()
    for action in (
        "/edit-staff",
        "/edit-interpreter",
        "/edit-intake",
        "/cancel-intake",
        "/edit-matter",
        "/reopen-matter",
        "/edit-deadline",
        "/cancel-deadline",
        "/correct-document",
        "/reverse-expense-decision",
        "/reverse-expense-payment",
        "/reverse-disbursement-decision",
        "/reverse-disbursement-payment",
    ):
        assert action in page, action
    screen.store.close()


def test_task81_security_headers_malformed_symlink_formula(clinic, tmp_path):
    import http.client
    import socket
    import threading

    from casebridge import csv_import
    from casebridge.screen import make_server

    screen = make_screen(tmp_path)
    # Formula injection escaped in export; symlink export refused.
    screen.handle(
        "/import-preview",
        {"token": screen.token, "text": HEADER + "=2+5+cmd,en,2,1000,evil@example.org\n"},
    )
    screen.handle("/import-apply", {"token": screen.token})
    text = csv_import.export_csv_text(screen.store, "persons")
    assert "'=2+5+cmd" in text and "\n=2+5" not in text
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    link = tmp_path / "persons-out.csv"
    link.symlink_to(victim)
    with pytest.raises(CasebridgeError, match="symlink"):
        csv_import.write_csv_export(screen.store, "persons", link)
    assert victim.read_text() == "keep me"
    # Backup symlink refused too.
    (tmp_path / "backup.json").symlink_to(victim)
    with pytest.raises(CasebridgeError, match="symlink"):
        screen.handle("/backup", {"token": screen.token})
    assert victim.read_text() == "keep me"
    (tmp_path / "backup.json").unlink()
    # Live HTTP: headers, duplicate Host, malformed lengths, token rotation.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = make_server(screen, port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/")
        resp = conn.getresponse()
        body = resp.read().decode()
        assert resp.status == 200
        assert "frame-ancestors 'none'" in resp.getheader("Content-Security-Policy")
        assert resp.getheader("X-Frame-Options") == "DENY"
        assert resp.getheader("X-Content-Type-Options") == "nosniff"
        assert resp.getheader("Cache-Control") == "no-store"
        assert "Any local user on this machine" in body  # local-read warning note
        old_token = screen.token
        import urllib.parse

        conn.request(
            "POST",
            "/backup",
            body=urllib.parse.urlencode({"token": old_token}),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 200 and screen.token != old_token
        for raw in (
            b"GET / HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nHost: evil.example\r\n\r\n" % port,
            b"POST /staff HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: abc\r\n\r\n" % port,
            b"POST /staff HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: -1\r\n\r\n" % port,
            b"POST /staff HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
            b"Content-Length: 999999999\r\n\r\n" % port,
            b"POST /staff HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: 2\r\n"
            b"Content-Type: application/x-www-form-urlencoded\r\n\r\n\xff\xff" % port,
        ):
            with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
                sock.sendall(raw)
                reply = sock.recv(4096).decode("latin-1")
            assert " 400 " in reply or " 403 " in reply or " 413 " in reply, reply[:120]
            assert "Traceback" not in reply
    finally:
        server.shutdown()
        server.server_close()
    screen.store.close()


def test_task89_a11y_english_forms(clinic, tmp_path):
    screen = make_screen(tmp_path)
    page = screen.page("error: name must be a non-blank string")
    assert 'name="viewport"' in page and "<style>" in page
    assert "<main" in page and "<header" in page and "Skip to content" in page
    assert 'role="alert"' in page and 'tabindex="-1"' in page
    assert 'aria-label="Working"' in page
    # English option labels, codes stay values; bdi/ltr isolation.
    assert ">attorney<" in page
    assert 'value="attorney"' in page and ">housing<" in page
    assert "<bdi" in page and 'dir="ltr"' in page
    # Input types/modes/accept/autocomplete.
    assert 'type="date"' in page and 'inputmode="numeric"' in page
    assert 'accept=".csv' in page and "autocomplete=" in page
    # Money unit + explanations everywhere.
    assert page.count("whole units") >= 6
    # Choice labels are examples, never the clinic's current values.
    assert "example 1800 = 1800.00 whole units" in page and "180000 cents" not in page
    assert "Open cases" in page and "smallest count shown in reports" in page
    # Required visibly marked.
    assert page.count("*") >= 10 and "Fields marked * are required" in page
    # Plain field errors with examples, no raw int() text.
    t = {"token": screen.token}
    with pytest.raises(CasebridgeError, match="Person number"):
        screen.handle(
            "/intake",
            {
                **t,
                "person_id": "x",
                "issue_area": "housing",
                "summary": "s",
                "received_on": "2026-01-05",
            },
        )
    try:
        screen.handle("/choices", {**t, "eligibility_base_cents": "abc"})
    except CasebridgeError as exc:
        assert "invalid literal" not in str(exc) and "example" in str(exc)
    else:
        raise AssertionError("choices abc accepted")
    screen.store.close()


def test_screen_add_adverse_after_screening_alerts_supervisor(tmp_path):
    from conftest import make_matter

    screen = make_screen(tmp_path)
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Ana", "role": "attorney", "languages": "en"})
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,sam@example.org\n"})
    screen.handle("/import-apply", t)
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
    assert "conflict=clear" in screen.handle("/screen", {**t, "intake_id": "1", "screener_id": "1"})
    clinic = {"store": screen.store, "attorney": {"id": 1}, "supervisor": {"id": 1}}
    make_matter(clinic, name="Harbor Properties")
    out = screen.handle("/add-adverse", {**t, "intake_id": "1", "name": "Harbor Properties"})
    assert "status=conflict_pending" in out
    assert "supervisor alert" in out
    screen.store.close()
