"""Today page: appointments, deadlines and attention for one day."""

import http.client
import threading
from datetime import date

import pytest

from casebridge.errors import CasebridgeError
from casebridge.screen import Screen, make_server


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "today.db"), str(choices))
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
        " VALUES (1, 1, 'housing', 'normal', 'eviction',"
        " 'accepted', '2026-01-02', '2026-01-02', '2026-01-02')"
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
        " (1, 1, 1, 1, '2026-01-06T10:00:00+00:00',"
        " '2026-01-06T11:00:00+00:00', 'office', 'sign papers', 'scheduled', '2026-01-02'),"
        " (2, 1, 1, 1, '2026-01-07T10:00:00+00:00',"
        " '2026-01-07T11:00:00+00:00', 'office', 'tomorrow', 'scheduled', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO deadlines (id, matter_id, title, kind, due_on, status, created_at)"
        " VALUES (1, 1, 'file answer', 'court', '2026-01-06', 'pending', '2026-01-02'),"
        " (2, 1, 'old filing', 'court', '2026-01-02', 'pending', '2026-01-02'),"
        " (3, 1, 'done thing', 'court', '2026-01-06', 'completed', '2026-01-02')"
    )
    conn.commit()
    return screen


def test_today_section_and_post_counts(tmp_path):
    screen = _screen(tmp_path)
    page = screen.page()
    assert "Today " in page
    # Hand counts for 2026-01-06: 1 appointment, 1 deadline due,
    # 1 overdue; tomorrow's appointment and completed deadline excluded.
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-06"})
    assert "appointments=1" in result
    assert "deadlines_due=1" in result
    assert "overdue=1" in result
    assert "sign papers" in result and "file answer" in result
    assert "tomorrow" not in result
    # Undo/fix reachable from the section: cancel + edit forms, tokened.
    assert 'action="/cancel-appointment"' in page
    assert 'action="/cancel-deadline"' in page
    assert 'action="/edit-deadline"' in page
    cancelled = screen.handle(
        "/cancel-appointment",
        {"token": screen.token, "appointment_id": "1", "confirm_cancel": "yes"},
    )
    assert "status=cancelled" in cancelled
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-06"})
    assert "appointments=0" in result
    with pytest.raises(CasebridgeError, match="form token"):
        screen.handle("/today", {"today": "2026-01-06"})
    with pytest.raises(CasebridgeError):
        screen.handle("/today", {"token": screen.token, "today": "06/01/2026"})
    screen.store.close()


def test_today_foreign_post_rejected(tmp_path):
    screen = _screen(tmp_path)
    server = make_server(screen, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = f"token={screen.token}&today={date.today().isoformat()}"
        for headers in (
            {"Origin": "http://evil.example", "Content-Type": "application/x-www-form-urlencoded"},
            {"Host": "evil.example", "Content-Type": "application/x-www-form-urlencoded"},
        ):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/today", body, headers)
            assert conn.getresponse().status == 403
            conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(
            "POST",
            "/today",
            "token=wrong&today=2026-01-06",
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert conn.getresponse().status == 403
        conn.close()
    finally:
        server.shutdown()
        screen.store.close()


def test_today_clinic_timezone_and_true_counts(tmp_path):
    import json

    screen = _screen(tmp_path)
    choices = json.loads(open("examples/workday/clinic-choices.json").read())
    choices["clinic_timezone"] = "Africa/Cairo"
    (tmp_path / "clinic-choices.json").write_text(json.dumps(choices))
    conn = screen.store.conn
    # 23:30 UTC on Jan 5 is 01:30 on Jan 6 in Cairo (UTC+2).
    conn.execute(
        "INSERT INTO appointments (id, matter_id, person_id, staff_id,"
        " starts_at, ends_at, mode, purpose, status, created_at) VALUES"
        " (3, 1, 1, 1, '2026-01-05T23:30:00+00:00',"
        " '2026-01-06T00:30:00+00:00', 'office', 'early clinic',"
        " 'scheduled', '2026-01-02')"
    )
    conn.executemany(
        "INSERT INTO deadlines (id, matter_id, title, kind, due_on, status,"
        " created_at) VALUES (?, 1, ?, 'court', '2026-01-01', 'pending',"
        " '2026-01-01')",
        [(100 + i, f"bulk {i}") for i in range(101)],
    )
    conn.commit()
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-06"})
    # Hand counts: appointments 2 (10:00Z + early clinic), overdue
    # 1 seeded + 101 bulk = 102, never capped at the 100 shown.
    assert "appointments=2" in result
    assert "early clinic" in result and "01:30" in result
    assert "overdue=102" in result
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-05"})
    assert "appointments=0" in result
    screen.store.close()


def test_today_extreme_offset_and_truncation_note(tmp_path):
    import json

    screen = _screen(tmp_path)
    choices = json.loads(open("examples/workday/clinic-choices.json").read())
    choices["clinic_timezone"] = "Pacific/Kiritimati"  # UTC+14
    (tmp_path / "clinic-choices.json").write_text(json.dumps(choices))
    conn = screen.store.conn
    # 23:00 at UTC-12 on Jan 4 is 01:00 on Jan 6 at UTC+14.
    conn.execute(
        "INSERT INTO appointments (id, matter_id, person_id, staff_id,"
        " starts_at, ends_at, mode, purpose, status, created_at) VALUES"
        " (4, 1, 1, 1, '2026-01-04T23:00:00-12:00',"
        " '2026-01-05T00:00:00-12:00', 'office', 'far offset',"
        " 'scheduled', '2026-01-02')"
    )
    conn.executemany(
        "INSERT INTO deadlines (id, matter_id, title, kind, due_on, status,"
        " created_at) VALUES (?, 1, ?, 'court', '2026-01-01', 'pending',"
        " '2026-01-01')",
        [(300 + i, f"bulk {i}") for i in range(101)],
    )
    conn.commit()
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-06"})
    assert "far offset" in result and "01:00" in result
    assert "overdue=102" in result and "shown 100 of 102" in result
    screen.store.close()


def test_today_database_error_says_unavailable_not_empty(tmp_path):
    from casebridge.screen_today import page_today

    screen = _screen(tmp_path)
    screen.store.conn.execute("DROP TABLE deadlines")
    screen.store.conn.commit()
    result = screen.handle("/today", {"token": screen.token, "today": "2026-01-06"})
    assert "day unavailable" in result
    assert "retry" in result
    assert "appointments=0" not in result
    assert "nothing scheduled" not in result
    page = page_today(screen, {"token": screen.token})
    assert "is unavailable" in page
    assert "retry" in page
    assert "appointments=0" not in page
    assert "No appointments today" not in page
    screen.store.close()
