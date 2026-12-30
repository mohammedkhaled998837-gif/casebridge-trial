"""Screening result displays minor units at the currency exponent."""

import json
from pathlib import Path

from casebridge import intakes
from tests.conftest import ACTOR


def test_screening_result_same_units_for_any_currency(tmp_path):
    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    # Same major-unit hand totals in each currency: limit
    # 1800 + 650 x 2 = 3100, income 2100. Stored minor units scale
    # by the ISO exponent (JPY 0 places, KWD 3, EGP 2).
    cases = (
        ("JPY", 1, "limit=3,100 JPY", "income=2,100 JPY"),
        ("KWD", 1000, "limit=3,100.000 KWD", "income=2,100.000 KWD"),
        ("EGP", 100, "limit=3,100.00 EGP", "income=2,100.00 EGP"),
    )
    money_fields = (
        "eligibility_base_cents",
        "eligibility_per_person_cents",
        "receipt_threshold_cents",
        "supervisor_threshold_cents",
    )
    for currency, per_major, limit_shown, income_shown in cases:
        choices_data = {**base, "clinic_currency": currency}
        for field in money_fields:
            choices_data[field] = base[field] // 100 * per_major
        choices = tmp_path / f"choices-{currency}.json"
        choices.write_text(json.dumps(choices_data))
        screen = Screen(str(tmp_path / f"s-{currency}.db"), str(choices))
        staff = intakes.add_staff(
            screen.store, ACTOR, name="Sara Screener", role="attorney", languages="en", capacity=5
        )
        person = intakes.add_person(
            screen.store,
            ACTOR,
            full_name="Mona Ali",
            language="ar",
            household_size=3,
            monthly_income_cents=2100 * per_major,
            contact="",
        )
        intake = intakes.add_intake(
            screen.store,
            ACTOR,
            person_id=person["id"],
            issue_area="housing",
            summary="eviction notice",
            received_on="2026-01-05",
        )
        message = screen.handle(
            "/screen",
            {
                "token": screen.token,
                "intake_id": str(intake["id"]),
                "screener_id": str(staff["id"]),
            },
        )
        assert limit_shown in message, message
        assert income_shown in message, message
        screen.store.close()
