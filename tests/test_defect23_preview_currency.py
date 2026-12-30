"""A preview is bound to the clinic currency it was previewed in.

Previewing an import while the clinic currency is JPY (no minor
unit) and then changing the clinic currency to KWD (three minor
digits) before applying must not silently reinterpret the same
amounts at the new exponent: 2100 previewed as 2100 JPY minor units
would otherwise be stored as 2,100,000 KWD minor units, a thousand
times what the user saw. Apply refuses, names both currencies, and
the user previews again under the new currency before applying.
"""

import json
import re

import pytest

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
ROW = HEADER + "Sam Lee,en,3,2100,s@x.org\n"


def _preview_id(message: str) -> str:
    match = re.search(r"preview_id=([\w-]+)", message)
    assert match, message
    return match.group(1)


def test_apply_after_currency_change_is_refused_not_reinterpreted(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(json.dumps({**CHOICES, "clinic_currency": "JPY"}))
    screen = Screen(str(tmp_path / "screen.db"), str(choices))
    token = {"token": screen.token}
    preview = screen.handle("/import-preview", {**token, "text": ROW})
    assert "would import 1" in preview, preview

    # The clinic currency changes between preview and apply.
    choices.write_text(json.dumps({**CHOICES, "clinic_currency": "KWD"}))
    with pytest.raises(CasebridgeError, match="JPY.*KWD|KWD.*JPY"):
        screen.handle("/import-apply", {**token, "preview_id": _preview_id(preview)})
    # Nothing was imported at either exponent.
    assert screen.store.conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0] == 0

    # Previewing again under KWD shows the new reading; applying that
    # preview stores the hand total 2100 KWD = 2,100,000 minor units.
    preview = screen.handle("/import-preview", {**token, "text": ROW})
    assert "would import 1" in preview, preview
    applied = screen.handle("/import-apply", {**token, "preview_id": _preview_id(preview)})
    assert "imported=1" in applied, applied
    income = screen.store.conn.execute("SELECT monthly_income_cents FROM persons").fetchone()[0]
    assert income == 2_100_000
