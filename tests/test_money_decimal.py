"""Decimal money entry: exact minor units, ambiguous refused by name."""

import json

import pytest

from casebridge import cli, settings
from casebridge.errors import CasebridgeError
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


def test_parse_money_minor_exact_and_ambiguous():
    assert settings.parse_money_minor("75.50") == 7550
    assert settings.parse_money_minor("75.5") == 7550
    assert settings.parse_money_minor("75") == 7500  # plain integer = whole units
    assert settings.parse_money_minor("-12.05") == -1205
    assert settings.parse_money_minor("0.01") == 1
    for bad in ("75.505", "1,000.00", "1.000", "75.", ".50", "7_500", "75.50.1", "x", ""):
        with pytest.raises(ValueError, match="amount"):
            settings.parse_money_minor(bad, field="amount_cents")


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps(CHOICES))
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    t = {"token": screen.token}
    screen.handle("/staff", {**t, "name": "Omar", "role": "attorney", "languages": "ar,en"})
    screen.handle("/staff", {**t, "name": "Sara", "role": "supervisor", "languages": "ar,en"})
    screen.handle("/import-preview", {**t, "text": HEADER + "Sam Lee,en,3,2100,s@x.org\n"})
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
    return screen, t


def test_screen_post_decimal_money_hand_total(tmp_path):
    screen, t = _screen(tmp_path)
    out = screen.handle(
        "/disbursement",
        {
            **t,
            "matter_id": "1",
            "description": "fee",
            "amount_cents": "75.50",
            "requested_by_staff_id": "1",
            "incurred_on": "2026-01-10",
        },
    )
    assert "disbursement id=1" in out
    out = screen.handle(
        "/expense",
        {
            **t,
            "person_id": "1",
            "description": "bus",
            "amount_cents": "24.50",
            "expense_on": "2026-01-10",
            "receipt_ref": "r1",
        },
    )
    assert "expense id=1" in out
    # Hand total: 75.50 + 24.50 = 100.00 = 10000 minor units.
    total = screen.store.conn.execute(
        "SELECT (SELECT amount_cents FROM matter_disbursements) +"
        " (SELECT amount_cents FROM client_expense_claims)"
    ).fetchone()[0]
    assert total == 10000
    with pytest.raises(CasebridgeError, match="amount_cents"):
        screen.handle(
            "/expense",
            {
                **t,
                "person_id": "1",
                "description": "bus",
                "amount_cents": "1,000.00",
                "expense_on": "2026-01-10",
                "receipt_ref": "r2",
            },
        )
    screen.store.close()


def test_cli_decimal_money_and_ambiguous_refused(tmp_path, capsys):
    db = str(tmp_path / "cli.db")
    assert cli.main(["--db", db, "--actor", "Omar", "--json", "init"]) == 0
    capsys.readouterr()
    assert (
        cli.main(
            [
                "--db",
                db,
                "--actor",
                "Omar",
                "--json",
                "staff-add",
                "--name",
                "Omar",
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
    capsys.readouterr()
    assert (
        cli.main(
            [
                "--db",
                db,
                "--actor",
                "Omar",
                "--json",
                "person-add",
                "--name",
                "Sam Lee",
                "--language",
                "en",
                "--household-size",
                "3",
                "--monthly-income-cents",
                "2100.00",
            ]
        )
        == 0
    )
    person = json.loads(capsys.readouterr().out)
    assert person["monthly_income_cents"] == 210000
    with pytest.raises(SystemExit) as exc:
        cli.main(
            [
                "--db",
                db,
                "--actor",
                "Omar",
                "--json",
                "person-add",
                "--name",
                "Bad",
                "--language",
                "en",
                "--household-size",
                "1",
                "--monthly-income-cents",
                "75.505",
            ]
        )
    assert exc.value.code == 2
    assert "monthly-income-cents" in capsys.readouterr().err
