"""Defect 5: printing must show only the names-hidden summary.

The today appointments list carries client names and the edit-person
result message carries phone and income; neither may reach paper.
"""

import re
from datetime import date

from casebridge.screen import Screen

NAME = "Secret Client"
PHONE = "0100-555-0199"


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "print.db"), str(choices))
    conn = screen.store.conn
    today = date.today().isoformat()
    conn.execute(
        "INSERT INTO staff (id, name, role, languages, capacity, active, created_at)"
        " VALUES (1, 'Ana Ruiz', 'attorney', 'en', 20, 1, '2026-01-01')"
    )
    conn.execute(
        "INSERT INTO persons (id, full_name, normalized_name, language,"
        " household_size, monthly_income_cents, contact, created_at)"
        f" VALUES (1, '{NAME}', 'secret client', 'en', 3, 210000,"
        f" '{PHONE}', '2026-01-01')"
    )
    conn.execute(
        "INSERT INTO intakes (id, person_id, issue_area, urgency, summary,"
        " status, received_on, created_at, updated_at)"
        " VALUES (1, 1, 'housing', 'normal', 'eviction',"
        " 'accepted', '2026-01-02', '2026-01-02', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO matters (id, intake_id, person_id, issue_area, title,"
        " status, priority, lead_staff_id, opened_on, created_at, updated_at)"
        " VALUES (1, 1, 1, 'housing', 'Secret housing', 'open', 'normal', 1,"
        " '2026-01-02', '2026-01-02', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO appointments (id, matter_id, person_id, staff_id,"
        " starts_at, ends_at, mode, purpose, status, created_at) VALUES"
        f" (1, 1, 1, 1, '{today}T10:00:00+00:00',"
        f" '{today}T11:00:00+00:00', 'office', 'sign papers', 'scheduled',"
        " '2026-01-02')"
    )
    conn.commit()
    return screen


def _print_block(page: str) -> str:
    found = re.search(r"@media print\{(.*?)\}</style>", page)
    assert found, "no @media print rule"
    return found.group(1)


def _assert_print_shows_only_summary(page: str) -> None:
    summary = re.search(r'<section class="print-summary">(.*?)</section>', page, re.S)
    assert summary, "no print-summary section"
    assert NAME not in summary.group(1)
    assert PHONE not in summary.group(1)
    assert "2,100" not in summary.group(1) and "210000" not in summary.group(1)
    # The summary sits inside <main>; printing hides every other part of
    # the page: body children other than <main>, and <main> children
    # other than the summary itself (today list, result message, ...).
    assert page.index("<main") < summary.start()
    block = _print_block(page)
    assert "body>*:not(main)" in block
    assert "main>*:not(.print-summary)" in block
    assert "display:none!important" in block
    assert ".print-summary{display:block" in block


def test_print_from_today_hides_appointment_names(tmp_path):
    screen = _screen(tmp_path)
    page = screen.page()
    # On screen the today list does show the client (not vacuous).
    today = re.search(r'<section data-section="today">(.*?)</section>', page, re.S)
    assert today and NAME in today.group(1)
    _assert_print_shows_only_summary(page)
    screen.store.close()


def test_print_from_edit_hides_message_phone_and_income(tmp_path):
    screen = _screen(tmp_path)
    message = screen.handle(
        "/edit-person",
        {
            "token": screen.token,
            "person_id": "1",
            "full_name": NAME,
            "language": "en",
            "contact": PHONE,
            "monthly_income_cents": "2100",
        },
    )
    assert PHONE in message and "income=" in message
    page = screen.page(message)
    # On screen the result message shows phone/income (not vacuous).
    result = re.search(r'<p id="result"[^>]*>(.*?)</p>', page, re.S)
    assert result and PHONE in result.group(1)
    _assert_print_shows_only_summary(page)
    screen.store.close()
