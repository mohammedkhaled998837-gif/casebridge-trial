"""Money inputs carry a step matching the currency's minor unit.

``type="number"`` defaults to ``step=1``, so the browser refused
75.500 in a three-place currency (KWD) and 75.50 in a two-place one
before the form ever reached the server. Clinic money fields carry
the clinic currency's ISO 4217 step. Grant money is in the grant's
own currency, which the page cannot know when it renders, so those
fields carry ``step="any"`` and the server still parses the amount
at that currency's exact exponent.
"""

import json
import re
from decimal import Decimal
from pathlib import Path

CLINIC_MONEY = {
    "/expense": ("amount_cents",),
    "/disbursement": ("amount_cents",),
    "/edit-person": ("monthly_income_cents",),
    "/choices": (
        "eligibility_base_cents",
        "eligibility_per_person_cents",
        "receipt_threshold_cents",
        "supervisor_threshold_cents",
    ),
}
GRANT_MONEY = {
    "/grant": ("amount_cents",),
    "/grant-budget": ("allocated_cents",),
    "/grant-expense": ("amount_cents",),
}


def _inputs_by_action(page: str) -> dict[str, dict[str, str]]:
    forms: dict[str, dict[str, str]] = {}
    for action, body in re.findall(
        r'<form[^>]*action="([^"]+)"[^>]*>(.*?)</form>', page, flags=re.S
    ):
        fields = forms.setdefault(action, {})
        for tag in re.findall(r"<input[^>]*>", body):
            name = re.search(r'name="([a-z_]+)"', tag)
            if name:
                fields[name.group(1)] = tag
    return forms


def _attr(tag: str, attr: str) -> str | None:
    match = re.search(rf'{attr}="([^"]*)"', tag)
    return match.group(1) if match else None


def test_money_fields_step_by_currency_digits(tmp_path):
    from casebridge.screen import Screen

    base = json.loads(Path("examples/workday/clinic-choices.json").read_text())
    # Hand totals: step is one minor unit -- JPY 1, EGP 0.01,
    # KWD 0.001; no currency chosen keeps two-place entry, 0.01.
    # The example amount in each currency must divide by the step
    # exactly, or the browser blocks the submit as a step mismatch.
    cases = (
        ("KWD", "0.001", "75.500"),
        ("EGP", "0.01", "75.50"),
        ("JPY", "1", "75"),
        ("", "0.01", "75.50"),
    )
    for currency, step, example in cases:
        choices = tmp_path / f"choices-{currency or 'none'}.json"
        choices.write_text(json.dumps({**base, "clinic_currency": currency}))
        screen = Screen(str(tmp_path / f"s-{currency or 'none'}.db"), str(choices))
        try:
            forms = _inputs_by_action(screen.page())
        finally:
            screen.store.close()
        assert Decimal(example) % Decimal(step) == 0
        for action, fields in CLINIC_MONEY.items():
            for field in fields:
                tag = forms[action][field]
                assert _attr(tag, "type") == "number", (currency, action, field, tag)
                assert _attr(tag, "step") == step, (currency, action, field, tag)
        for action, fields in GRANT_MONEY.items():
            for field in fields:
                tag = forms[action][field]
                assert _attr(tag, "type") == "number", (currency, action, field, tag)
                assert _attr(tag, "step") == "any", (currency, action, field, tag)
        # No money input anywhere is left for the browser to refuse,
        # and none carries the attribute twice.
        for action, fields in forms.items():
            for field, tag in fields.items():
                if field.endswith("_cents"):
                    assert tag.count("step=") == 1, (currency, action, field, tag)
        # Whole-number fields keep the default whole step.
        assert _attr(forms["/choices"]["staff_capacity"], "step") is None
