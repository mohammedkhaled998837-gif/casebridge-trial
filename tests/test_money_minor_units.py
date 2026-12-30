"""Money entry uses the chosen currency's ISO 4217 minor unit."""

import json
from pathlib import Path

import pytest

from casebridge import intakes, settings
from tests.conftest import ACTOR


def test_parse_money_minor_uses_currency_exponent():
    # Hand totals: JPY has no minor unit; KWD has 1000 fils per dinar.
    assert settings.parse_money_minor("75", currency="JPY") == 75
    assert settings.parse_money_minor("75.00", currency="JPY") == 75
    assert settings.parse_money_minor("75.500", currency="KWD") == 75_500
    assert settings.parse_money_minor("75.5", currency="KWD") == 75_500
    assert settings.parse_money_minor("75.50", currency="EGP") == 7_550
    with pytest.raises(ValueError, match="amount_cents"):
        settings.parse_money_minor("75.50", currency="JPY")
    with pytest.raises(ValueError, match="amount_cents"):
        settings.parse_money_minor("75.5055", currency="KWD")
    with pytest.raises(ValueError, match="amount_cents"):
        settings.parse_money_minor("1.000", currency="EGP")


def test_edit_person_income_uses_clinic_currency_minor_units(tmp_path):
    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    cases = (("JPY", "75.00", 75, "income=75 JPY"), ("KWD", "75.500", 75_500, "income=75.500 KWD"))
    for currency, typed, stored, shown in cases:
        choices = tmp_path / f"choices-{currency}.json"
        choices.write_text(json.dumps({**base, "clinic_currency": currency}))
        screen = Screen(str(tmp_path / f"s-{currency}.db"), str(choices))
        person = intakes.add_person(
            screen.store,
            ACTOR,
            full_name="Mona Ali",
            language="ar",
            household_size=3,
            monthly_income_cents=1,
            contact="",
        )
        message = screen.handle(
            "/edit-person",
            {
                "token": screen.token,
                "person_id": str(person["id"]),
                "full_name": "Mona Ali",
                "language": "ar",
                "monthly_income_cents": typed,
            },
        )
        row = screen.store.conn.execute(
            "SELECT monthly_income_cents FROM persons WHERE id = ?", (person["id"],)
        ).fetchone()
        assert row[0] == stored
        assert shown in message, message
        screen.store.close()


def test_cli_money_and_csv_use_chosen_currency(tmp_path):
    """CLI --currency drives money args and csv-import/export alike.

    Hand totals: JPY 75 has no minor unit, stored 75; KWD 75.500 is
    75*1000+500 = 75500 fils; csv KWD 12.345 stored 12345; export
    of JPY income 75 writes 75, never 0.75.
    """
    from casebridge.cli import main
    from casebridge.store import Store

    # One saved clinic currency per database, so each currency gets
    # its own database; mixing them would reinterpret stored amounts.
    db = tmp_path / "clinic-jpy.db"
    base = ["--db", str(db), "--actor", ACTOR]
    assert (
        main(
            [
                *base,
                "--currency",
                "JPY",
                "person-add",
                "--name",
                "Yuki Tanaka",
                "--language",
                "en",
                "--household-size",
                "2",
                "--monthly-income-cents",
                "75",
            ]
        )
        == 0
    )
    out = tmp_path / "export.csv"
    assert main([*base, "--currency", "JPY", "csv-export", "persons", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert ",75," in text and "0.75" not in text

    db = tmp_path / "clinic-kwd.db"
    base = ["--db", str(db), "--actor", ACTOR]
    assert (
        main(
            [
                *base,
                "--currency",
                "KWD",
                "person-add",
                "--name",
                "Laila Haddad",
                "--language",
                "ar",
                "--household-size",
                "4",
                "--monthly-income-cents",
                "75.500",
            ]
        )
        == 0
    )
    people = tmp_path / "people.csv"
    people.write_text(
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Omar Farouk,ar,3,12.345,\n",
        encoding="utf-8",
    )
    assert main([*base, "--currency", "KWD", "csv-import", "persons", str(people)]) == 0
    store = Store(str(db))
    rows = dict(
        store.conn.execute("SELECT full_name, monthly_income_cents FROM persons").fetchall()
    )
    store.close()
    assert rows == {"Laila Haddad": 75_500, "Omar Farouk": 12_345}


def test_unknown_currency_refused_and_zero_exponent_complete(tmp_path):
    """A mistyped code must not guess exponent 2; BIF has none.

    Hand totals: BIF 4321 stored 4321; ZZZ/KWR are not ISO 4217
    codes, so CLI refuses naming --currency and stores nobody.
    """
    from casebridge.cli import main
    from casebridge.store import Store

    db = tmp_path / "clinic.db"
    base = ["--db", str(db), "--actor", ACTOR]
    assert (
        main(
            [
                *base,
                "--currency",
                "BIF",
                "person-add",
                "--name",
                "Aline Ndayisenga",
                "--language",
                "en",
                "--household-size",
                "2",
                "--monthly-income-cents",
                "4321",
            ]
        )
        == 0
    )
    for bad in ("ZZZ", "KWR"):
        with pytest.raises(SystemExit) as exc:
            main(
                [
                    *base,
                    "--currency",
                    bad,
                    "person-add",
                    "--name",
                    "Nobody Here",
                    "--language",
                    "en",
                    "--household-size",
                    "1",
                    "--monthly-income-cents",
                    "10",
                ]
            )
        assert exc.value.code == 2
    store = Store(str(db))
    rows = store.conn.execute("SELECT full_name, monthly_income_cents FROM persons").fetchall()
    store.close()
    assert [tuple(row) for row in rows] == [("Aline Ndayisenga", 4321)]
    with pytest.raises(ValueError, match="ZZZ"):
        settings.parse_money_minor("10", currency="ZZZ")
