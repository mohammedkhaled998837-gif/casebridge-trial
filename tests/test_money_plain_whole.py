"""Plain money = whole units: 75 is 75.00, stored 7500 minor."""

import json

import pytest

from casebridge import cli, settings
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


def test_plain_is_whole_and_ambiguous_refused():
    assert settings.parse_money_minor("75") == 7500
    assert settings.parse_money_minor("75.00") == 7500
    assert settings.parse_money_minor("75.50") == 7550
    assert settings.parse_money_minor("0.75") == 75
    assert settings.parse_money_minor("-12") == -1200
    for bad in ("1,000", "75.505", "1.000", "7_5", ".", "abc", ""):
        with pytest.raises(ValueError, match="amount_cents"):
            settings.parse_money_minor(bad, field="amount_cents")


def test_screen_cli_csv_hand_total(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps(CHOICES))
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    page = screen.page()
    assert "75 = 75.00" in page
    assert "= cents" not in page and "whole units" in page
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Omar", "role": "attorney", "languages": "ar,en"})
    # CSV plain 2100 whole -> stored 210000 minor.
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,s@x.org\n"})
    screen.handle("/import-apply", t)
    income = screen.store.conn.execute("SELECT monthly_income_cents FROM persons").fetchone()[0]
    assert income == 210000
    for desc, amount in (("plain", "75"), ("decimal", "24.50")):
        screen.handle(
            "/expense",
            {
                **t,
                "person_id": "1",
                "description": desc,
                "amount_cents": amount,
                "expense_on": "2026-01-10",
                "receipt_ref": desc,
            },
        )
    amounts = [
        row[0]
        for row in screen.store.conn.execute(
            "SELECT amount_cents FROM client_expense_claims ORDER BY id"
        )
    ]
    # Hand total: 75.00 + 24.50 = 99.50 = 9950 minor.
    assert amounts == [7500, 2450]
    assert sum(amounts) == 9950
    screen.store.close()
    # CLI plain 2100 whole -> stored 210000 minor.
    db = str(tmp_path / "cli.db")
    assert cli.main(["--db", db, "--actor", "Ana", "init"]) == 0
    assert (
        cli.main(
            [
                "--db",
                db,
                "--actor",
                "Ana",
                "staff-add",
                "--name",
                "Ana",
                "--role",
                "attorney",
                "--languages",
                "en",
                "--capacity",
                "20",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "--db",
                db,
                "--actor",
                "Ana",
                "person-add",
                "--name",
                "Sam Lee",
                "--language",
                "en",
                "--household-size",
                "3",
                "--monthly-income-cents",
                "2100",
            ]
        )
        == 0
    )
