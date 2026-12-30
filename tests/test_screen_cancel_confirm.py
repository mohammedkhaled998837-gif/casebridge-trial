"""Cancel confirmation showing name/time + forms grouped in sections."""

import http.client
import re
import threading
from datetime import date

import pytest

from casebridge.errors import CasebridgeError
from casebridge.screen import Screen, make_server


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "cancel.db"), str(choices))
    today = date.today().isoformat()
    conn = screen.store.conn
    conn.execute(
        "INSERT INTO staff (id, name, role, languages, capacity, active, created_at)"
        " VALUES (1, 'Ana Ruiz', 'attorney', 'en', 20, 1, '2026-01-01')"
    )
    conn.execute(
        "INSERT INTO persons (id, full_name, normalized_name, language,"
        " household_size, monthly_income_cents, created_at)"
        " VALUES (1, 'Sam Lee', 'sam lee', 'en', 3, 210000, '2026-01-01')"
    )
    conn.execute(
        "INSERT INTO intakes (id, person_id, issue_area, urgency, summary,"
        " status, received_on, created_at, updated_at)"
        " VALUES (1, 1, 'housing', 'normal', 'eviction help',"
        " 'accepted', '2026-01-02', '2026-01-02', '2026-01-02'),"
        " (2, 1, 'housing', 'normal', 'second request',"
        " 'new', '2026-01-03', '2026-01-03', '2026-01-03')"
    )
    conn.execute(
        "INSERT INTO matters (id, intake_id, person_id, issue_area, title,"
        " status, priority, lead_staff_id, opened_on, created_at, updated_at)"
        " VALUES (1, 1, 1, 'housing', 'Sam housing', 'open', 'normal', 1,"
        " '2026-01-02', '2026-01-02', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO appointments (id, matter_id, person_id, staff_id,"
        " starts_at, ends_at, mode, purpose, status, created_at) VALUES"
        f" (1, 1, 1, 1, '{today}T10:00:00+00:00',"
        f" '{today}T11:00:00+00:00', 'office', 'sign papers', 'scheduled', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO deadlines (id, matter_id, title, kind, due_on, status, created_at)"
        f" VALUES (1, 1, 'file answer', 'court', '{today}', 'pending', '2026-01-02')"
    )
    conn.commit()
    return screen, today


def _status(screen, table, row_id=1):
    return screen.store.conn.execute(
        f"SELECT status FROM {table} WHERE id = ?", (row_id,)
    ).fetchone()[0]


def test_cancel_needs_confirmation_showing_name_and_time(tmp_path):
    screen, today = _screen(tmp_path)
    page = screen.page()
    # Confirmation label names the person and the time/date before cancelling.
    assert 'name="confirm_cancel"' in page
    assert "Sam Lee" in page and "10:00" in page
    assert "file answer" in page and today in page
    # Without the tick nothing is cancelled, refusal names the field.
    with pytest.raises(CasebridgeError, match="confirm_cancel"):
        screen.handle("/cancel-appointment", {"token": screen.token, "appointment_id": "1"})
    assert _status(screen, "appointments") == "scheduled"
    with pytest.raises(CasebridgeError, match="confirm_cancel"):
        screen.handle(
            "/cancel-deadline",
            {"token": screen.token, "deadline_id": "1", "on": today, "reason": "dup"},
        )
    assert _status(screen, "deadlines") == "pending"
    with pytest.raises(CasebridgeError, match="confirm_cancel"):
        screen.handle(
            "/cancel-intake", {"token": screen.token, "intake_id": "2", "reason": "withdrew"}
        )
    assert _status(screen, "intakes", 2) == "new"
    # With the tick each cancel goes through exactly once.
    out = screen.handle(
        "/cancel-appointment",
        {"token": screen.token, "appointment_id": "1", "confirm_cancel": "yes"},
    )
    assert "status=cancelled" in out
    out = screen.handle(
        "/cancel-deadline",
        {
            "token": screen.token,
            "deadline_id": "1",
            "on": today,
            "reason": "dup",
            "confirm_cancel": "yes",
        },
    )
    assert "status=waived" in out
    out = screen.handle(
        "/cancel-intake",
        {"token": screen.token, "intake_id": "2", "reason": "withdrew", "confirm_cancel": "yes"},
    )
    assert "status=declined" in out
    screen.store.close()


def test_forms_grouped_in_named_sections(tmp_path):
    screen, _today = _screen(tmp_path)
    page = screen.page()
    sections = re.findall(r'<section[^>]*data-section="([a-z-]+)"', page)
    for name in (
        "today",
        "choices",
        "staff",
        "import",
        "intake",
        "matter",
        "expense",
        "end-day",
        "edit",
    ):
        assert name in sections, sections
    # Every form sits inside a named section (header language/actor excluded
    # only if before the first section; count forms after it).
    first = page.index("data-section=")
    tail = page[first:]
    assert tail.count("<form") > 30
    # Edit/expense forms carry sub-section headings.
    assert page.count("<h3>") >= 8
    screen.store.close()


def test_cancel_foreign_post_and_bad_token_rejected(tmp_path):
    screen, _today = _screen(tmp_path)
    server = make_server(screen, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = f"token={screen.token}&appointment_id=1&confirm_cancel=yes"
        for headers in (
            {"Origin": "http://evil.example", "Content-Type": "application/x-www-form-urlencoded"},
            {"Host": "evil.example", "Content-Type": "application/x-www-form-urlencoded"},
        ):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/cancel-appointment", body, headers)
            assert conn.getresponse().status == 403
            conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(
            "POST",
            "/cancel-appointment",
            "token=wrong&appointment_id=1&confirm_cancel=yes",
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert conn.getresponse().status == 403
        conn.close()
        assert _status(screen, "appointments") == "scheduled"
    finally:
        server.shutdown()
        screen.store.close()
