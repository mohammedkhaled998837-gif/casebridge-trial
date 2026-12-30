"""Money case 12: a correction today keeps the old document's terms.

Hand numbers: a grant of 1,000.00 EGP with a 1,000.00 budget line and
900.00 spent. Correcting only the funder's name leaves 1,000.00 and
900.00 exactly (difference 0.00). Changing the currency to JPY after
that money was recorded would reinterpret 900.00 EGP (90,000 minor
units) as 90,000 JPY, so it is refused by name; lowering the amount
to 950.00, below the 1,000.00 already allocated, is refused too. A
grant with no money recorded yet may still correct a currency typo.
"""

import pytest

from casebridge import funding
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def _active_grant(clinic):
    store = clinic["store"]
    programme = funding.add_programme(
        store, ACTOR, name="Housing", issue_area="housing", description="advice"
    )
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=100_000,
        currency="EGP",
        applied_on="2026-01-01",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    return funding.transition_grant(store, ACTOR, grant["id"], to_status="active")


def test_correction_keeps_recorded_money_terms(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=100_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=90_000,
        spent_on="2026-03-01",
        description="payroll",
    )
    # A word-only correction changes no money: 1,000.00 stays 1,000.00.
    corrected = funding.update_grant(store, ACTOR, grant["id"], funder="City Fund")
    assert corrected["amount_cents"] == 100_000
    assert corrected["spent_cents"] == 90_000
    assert corrected["remaining_cents"] == 10_000
    assert corrected["currency"] == "EGP"
    with pytest.raises(RuleError, match="reinterpret"):
        funding.update_grant(store, ACTOR, grant["id"], currency="JPY")
    with pytest.raises(RuleError, match="already committed"):
        funding.update_grant(store, ACTOR, grant["id"], amount_cents=95_000)
    after = funding.get_grant(store, grant["id"])
    assert after["currency"] == "EGP"
    assert after["amount_cents"] == 100_000
    assert after["spent_cents"] == 90_000


def test_currency_typo_correctable_before_money_recorded(clinic):
    store = clinic["store"]
    grant = _active_grant(clinic)
    corrected = funding.update_grant(store, ACTOR, grant["id"], currency="GBP")
    assert corrected["currency"] == "GBP"
    assert corrected["amount_cents"] == 100_000
