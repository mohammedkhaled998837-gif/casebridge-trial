"""Summary sentence with links to sections/records on the screen."""

import http.client
import threading
from datetime import date, timedelta

from casebridge.screen import Screen, make_server


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "summary.db"), str(choices))
    conn = screen.store.conn
    yesterday = (date.today() - timedelta(days=1)).isoformat()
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
        "INSERT INTO deadlines (id, matter_id, title, kind, due_on, status, created_at)"
        " VALUES (1, 1, 'old filing', 'court', ?, 'pending', '2026-01-02')",
        (yesterday,),
    )
    conn.execute(
        "INSERT INTO appointments (id, matter_id, person_id, staff_id,"
        " starts_at, ends_at, mode, purpose, status, created_at) VALUES"
        " (1, 1, 1, 1, '2027-01-06T10:00:00+00:00',"
        " '2027-01-06T11:00:00+00:00', 'office', 'sign', 'scheduled', '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO documents (id, matter_id, name, required, status, created_at)"
        " VALUES (1, 1, 'lease', 1, 'needed', '2026-01-02')"
    )
    conn.commit()
    return screen


def test_summary_sentence_links_counts(tmp_path):
    screen = _screen(tmp_path)
    page = screen.page()
    # Hand counts: 1 open matter, 1 overdue deadline, 1 scheduled
    # appointment, 1 outstanding document, 0 open referrals.
    assert 'class="summary-sentence"' in page
    for anchor in ('href="#today"', 'href="#matter"', 'href="#waitlist"', 'href="#end-day"'):
        assert anchor in page, anchor
    for target in ('id="today"', 'id="matter"', 'id="waitlist"', 'id="end-day"'):
        assert target in page, target
    sentence = page.split('class="summary-sentence"', 1)[1].split("</p>", 1)[0]
    assert "1" in sentence and "0" in sentence
    screen.store.close()


def test_summary_foreign_post_rejected(tmp_path):
    screen = _screen(tmp_path)
    server = make_server(screen, 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for body, headers in (
            (
                f"token={screen.token}&today={date.today().isoformat()}",
                {"Origin": "http://evil.example"},
            ),
            ("token=wrong&today=2026-01-06", {}),
        ):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(
                "POST",
                "/today",
                body,
                {**headers, "Content-Type": "application/x-www-form-urlencoded"},
            )
            assert conn.getresponse().status == 403
            conn.close()
    finally:
        server.shutdown()
        screen.store.close()
