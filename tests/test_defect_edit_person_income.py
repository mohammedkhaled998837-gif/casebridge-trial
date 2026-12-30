"""Defects slice 1: cross-part mismatches found by hand, not new choices."""

from casebridge import intakes
from tests.conftest import ACTOR


def test_edit_person_screen_result_shows_income_in_whole_units(tmp_path):
    import json
    from pathlib import Path

    from casebridge.screen import Screen

    choices = tmp_path / "clinic-choices.json"
    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    choices.write_text(json.dumps({**base, "clinic_currency": "EGP"}))
    screen = Screen(str(tmp_path / "s.db"), str(choices))
    person = intakes.add_person(
        screen.store,
        ACTOR,
        full_name="Mona Ali",
        language="ar",
        household_size=3,
        monthly_income_cents=210_000,
        contact="",
    )
    message = screen.handle(
        "/edit-person",
        {
            "token": screen.token,
            "person_id": str(person["id"]),
            "full_name": "Mona Ali",
            "language": "ar",
            "monthly_income_cents": "2100",
        },
    )
    # User typed 2100 whole units; format_money reads 2,100.00 EGP
    # back, not the raw minor-unit 210000.
    assert "income=2,100.00 EGP" in message
    assert "income=210000" not in message


def test_edit_person_income_same_units_for_any_currency(tmp_path):
    # Entry and display both use the currency exponent: JPY has no
    # minor unit, KWD has three places, EGP two.
    import json
    from pathlib import Path

    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    cases = (
        ("JPY", "4321", "income=4,321 JPY"),
        ("KWD", "4321.500", "income=4,321.500 KWD"),
        ("EGP", "4321.50", "income=4,321.50 EGP"),
    )
    for currency, typed, shown in cases:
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
        assert shown in message, message
        screen.store.close()
