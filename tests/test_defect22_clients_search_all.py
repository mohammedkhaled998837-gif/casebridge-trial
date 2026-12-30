"""Client picker must search every client, not silently stop at 1000.

The picker search box filters the options loaded into the page, so a
client past the first 1000 alphabetically could never be found or
chosen, and nothing on the page said the list was cut.
"""

import re

from casebridge.screen import Screen


def test_client_picker_includes_clients_beyond_first_1000(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "clients.db"), str(choices))
    # Seed efficiently in one batch: 1005 clients, names padded so
    # alphabetical order is numeric order; Client 1005 is past any
    # first-1000 cut.
    screen.store.conn.executemany(
        "INSERT INTO persons (id, full_name, normalized_name, language,"
        " household_size, monthly_income_cents, created_at)"
        " VALUES (?, ?, ?, 'en', 1, 0, '2026-01-01')",
        [(i, f"Client {i:04d}", f"client {i:04d}") for i in range(1, 1006)],
    )
    screen.store.conn.commit()

    page = screen.page()

    assert 'name="person_id_search"' in page
    selects = re.findall(r'<select name="person_id"[^>]*>(.*?)</select>', page, flags=re.S)
    assert selects
    for select in selects:
        assert ">Client 1005 (#1005)</option>" in select
        assert select.count("<option") >= 1005
    screen.store.close()
