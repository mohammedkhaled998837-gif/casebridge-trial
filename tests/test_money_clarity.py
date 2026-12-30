"""Plain money is whole units: 75 is 75.00, stored 7500 minor."""

import json

import pytest

from casebridge import cli
from casebridge.screen import Screen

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
HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"


def test_cli_help_says_plain_number_is_whole_units(capsys):
    with pytest.raises(SystemExit):
        cli.main(["person-add", "--help"])
    help_text = capsys.readouterr().out
    assert "75.00" in help_text
    assert "plain 75 = 75.00" in help_text


def test_screen_labels_and_post_plain_vs_whole(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps(CHOICES))
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    page = screen.page()
    assert "75.00" in page
    assert "75 = 75.00" in page
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Omar", "role": "attorney", "languages": "ar,en"})
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,s@x.org\n"})
    screen.handle("/import-apply", t)
    screen.handle(
        "/expense",
        {
            **t,
            "person_id": "1",
            "description": "plain",
            "amount_cents": "75",
            "expense_on": "2026-01-10",
            "receipt_ref": "r1",
        },
    )
    screen.handle(
        "/expense",
        {
            **t,
            "person_id": "1",
            "description": "whole",
            "amount_cents": "75.00",
            "expense_on": "2026-01-10",
            "receipt_ref": "r2",
        },
    )
    amounts = [
        row[0]
        for row in screen.store.conn.execute(
            "SELECT amount_cents FROM client_expense_claims ORDER BY id"
        )
    ]
    # Hand check: plain 75 whole + 75.00 whole = 150.00 = 15000 minor.
    assert amounts == [7500, 7500]
    assert sum(amounts) == 15000
    en_page = screen.page()
    for note in ("1800.00", "650.00", "25.00", "500.00", "75 = 75.00 whole units"):
        assert note in en_page
    screen.store.close()
