"""Grant money is read in the grant's saved currency, and the
database keeps one saved clinic currency.

A KWD grant (1000 fils per dinar) must read a plain ``75`` expense
as 75000 fils even when no ``--currency`` is passed, and a
``--currency EGP`` on that grant's commands must be refused instead
of silently storing 7500. Likewise the clinic currency saved in the
database cannot be changed once amounts exist, or every stored
minor unit would be reinterpreted.
"""

import json
from pathlib import Path

import pytest

from casebridge import funding
from casebridge.cli import main
from casebridge.errors import CasebridgeError
from casebridge.store import Store
from tests.conftest import ACTOR


def _kwd_grant(store):
    programme = funding.add_programme(store, ACTOR, name="Housing", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=1_000_000,  # 1000.000 KWD
        currency="KWD",
        reference="KW-1",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    return grant


def test_defect19_grant_amounts_use_saved_grant_currency(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    store = Store(str(db))
    grant = _kwd_grant(store)
    store.close()
    base = ["--db", str(db), "--actor", ACTOR]
    gid = str(grant["id"])

    # No --currency: plain 75 is 75.000 KWD = 75000 fils, hand-checked.
    assert (
        main([*base, "grant-budget", gid, "--category", "staffing", "--allocated-cents", "75"]) == 0
    )
    assert (
        main(
            [
                *base,
                "grant-expense",
                gid,
                "--category",
                "staffing",
                "--amount-cents",
                "75",
                "--spent-on",
                "2026-02-01",
                "--description",
                "payroll",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                *base,
                "grant-payment-schedule",
                gid,
                "--amount-cents",
                "10.500",
                "--due-on",
                "2026-03-01",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # A different --currency is refused, nothing more is stored.
    code = main(
        [
            *base,
            "--currency",
            "EGP",
            "grant-expense",
            gid,
            "--category",
            "staffing",
            "--amount-cents",
            "1",
            "--spent-on",
            "2026-02-02",
            "--description",
            "wrong currency",
        ]
    )
    assert code != 0
    assert "KWD" in capsys.readouterr().err

    store = Store(str(db))
    rows = store.conn.execute(
        "SELECT allocated_cents FROM grant_budgets WHERE grant_id = ?", (grant["id"],)
    ).fetchall()
    expenses = store.conn.execute(
        "SELECT amount_cents FROM grant_expenses WHERE grant_id = ?", (grant["id"],)
    ).fetchall()
    payments = store.conn.execute(
        "SELECT amount_cents FROM grant_payments WHERE grant_id = ?", (grant["id"],)
    ).fetchall()
    store.close()
    assert [tuple(r) for r in rows] == [(75_000,)]
    assert [tuple(r) for r in expenses] == [(75_000,)]
    assert [tuple(r) for r in payments] == [(10_500,)]


def test_defect19_grant_add_amount_uses_grant_currency(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    base = ["--db", str(db), "--actor", ACTOR]
    assert main([*base, "programme-add", "--name", "Housing", "--issue", "housing"]) == 0
    capsys.readouterr()
    # Global --currency EGP must not rescale a KWD grant's amount.
    code = main(
        [
            *base,
            "--currency",
            "EGP",
            "grant-add",
            "--programme-id",
            "1",
            "--funder",
            "City Foundation",
            "--amount-cents",
            "75",
            "--currency",
            "KWD",
        ]
    )
    assert code != 0
    capsys.readouterr()
    assert (
        main(
            [
                *base,
                "grant-add",
                "--programme-id",
                "1",
                "--funder",
                "City Foundation",
                "--amount-cents",
                "75",
                "--currency",
                "KWD",
            ]
        )
        == 0
    )
    capsys.readouterr()
    store = Store(str(db))
    rows = store.conn.execute("SELECT amount_cents, currency FROM grants").fetchall()
    store.close()
    # Hand-checked: 75.000 KWD = 75000 fils, and the refused attempt
    # stored nothing.
    assert [tuple(r) for r in rows] == [(75_000, "KWD")]


def test_defect19_database_currency_saved_and_change_refused_with_amounts(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    base = ["--db", str(db), "--actor", ACTOR]

    def person(name, currency_args, income):
        return main(
            [
                *base,
                *currency_args,
                "person-add",
                "--name",
                name,
                "--language",
                "ar",
                "--household-size",
                "2",
                "--monthly-income-cents",
                income,
            ]
        )

    # First money fixes the database currency: 75 EGP = 7500.
    assert person("Mona Ali", ["--currency", "EGP"], "75") == 0
    capsys.readouterr()
    # Changing it while amounts exist is refused.
    assert person("Laila Haddad", ["--currency", "KWD"], "75.500") != 0
    assert "EGP" in capsys.readouterr().err
    # No --currency now reads in the saved EGP: plain 10 = 1000.
    assert person("Omar Farouk", [], "10") == 0
    capsys.readouterr()
    store = Store(str(db))
    rows = dict(
        store.conn.execute("SELECT full_name, monthly_income_cents FROM persons").fetchall()
    )
    store.close()
    assert rows == {"Mona Ali": 7_500, "Omar Farouk": 1_000}


def test_defect19_choices_currency_change_refused_with_amounts(tmp_path):
    from casebridge import intakes
    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    choices = tmp_path / "choices.json"
    choices.write_text(json.dumps({**base, "clinic_currency": "EGP"}))
    screen = Screen(str(tmp_path / "s.db"), str(choices))
    intakes.add_person(
        screen.store,
        ACTOR,
        full_name="Mona Ali",
        language="ar",
        household_size=2,
        monthly_income_cents=7_500,
        contact="",
    )
    form = {
        "token": screen.token,
        "clinic_currency": "KWD",
        "eligibility_base_cents": "1800",
        "eligibility_per_person_cents": "650",
        "eligibility_borderline_percent": "125",
        "staff_capacity": "20",
        "receipt_threshold_cents": "25",
        "supervisor_threshold_cents": "500",
        "small_cell_threshold": "5",
        "attention_within_days": "14",
    }
    with pytest.raises(CasebridgeError, match="EGP"):
        screen.handle("/choices", form)
    assert json.loads(choices.read_text())["clinic_currency"] == "EGP"
    screen.store.close()


def test_defect19_saved_currency_travels_with_export(tmp_path):
    from casebridge import clinic_currency, transfer

    source = Store(str(tmp_path / "source.db"))
    clinic_currency.set_currency(source.conn, "KWD")
    bundle = transfer.export_bundle(source)
    source.close()
    target = Store(str(tmp_path / "target.db"))
    transfer.import_bundle(target, ACTOR, bundle)
    assert clinic_currency.saved_currency(target.conn) == "KWD"
    target.close()
