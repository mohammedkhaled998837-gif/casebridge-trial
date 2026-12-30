"""Resaving clinic choices unchanged must not rescale money limits.

The choices page displayed every ``_cents`` limit divided by 100,
while saving parsed the field at the clinic currency's ISO 4217
exponent. In JPY (exponent 0) an unchanged resave shrank each limit
a hundredfold; in KWD (exponent 3) it grew each limit tenfold.
"""

import json
import re
from pathlib import Path

MONEY_FIELDS = (
    "eligibility_base_cents",
    "eligibility_per_person_cents",
    "receipt_threshold_cents",
    "supervisor_threshold_cents",
)
OTHER_FIELDS = (
    "eligibility_borderline_percent",
    "staff_capacity",
    "small_cell_threshold",
    "attention_within_days",
)


def _shown(page: str, field: str) -> str:
    match = re.search(rf'name="{field}" value="([^"]*)"', page)
    assert match is not None, field
    return match.group(1)


def test_choices_resave_unchanged_keeps_money_limits(tmp_path):
    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    # Hand totals: the same major-unit limits in each currency --
    # base 1800, per person 650, receipt 25, supervisor 500 -- stored
    # at the currency exponent (JPY 1, EGP 100, KWD 1000 per major).
    for currency, per_major in (("JPY", 1), ("EGP", 100), ("KWD", 1000)):
        choices_data = {**base, "clinic_currency": currency}
        for field in MONEY_FIELDS:
            choices_data[field] = base[field] // 100 * per_major
        choices = tmp_path / f"choices-{currency}.json"
        choices.write_text(json.dumps(choices_data))
        screen = Screen(str(tmp_path / f"s-{currency}.db"), str(choices))
        page = screen.page()
        form = {"token": screen.token, "clinic_currency": currency}
        for field in MONEY_FIELDS + OTHER_FIELDS:
            form[field] = _shown(page, field)
        version = re.search(r'name="choices_version" value="([^"]*)"', page)
        if version:
            form["choices_version"] = version.group(1)
        assert screen.handle("/choices", form) == "clinic choices saved"
        saved = json.loads(choices.read_text())
        for field in MONEY_FIELDS:
            assert saved[field] == choices_data[field], (currency, field, saved[field])
        screen.store.close()
