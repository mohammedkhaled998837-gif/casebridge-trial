"""Voiding a grant expense carries its own day (money cases 5 and 8).

Hand numbers: grant 100000, staffing line 60000, March expense
50000 spent 2026-03-01. Voiding it on 2026-04-10 must leave the
March report spent at 50000 (remaining 50000) and free April:
spent 0, remaining 100000, category remaining back to 60000.
A future void day and a void day before the spend are refused by
name and record nothing.
"""

from datetime import date, timedelta

import pytest

from casebridge import funding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_voided_grant_expense_keeps_its_spent_month(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=100_000,
        currency="EGP",
        reference="CF-2026-1",
        applied_on="2025-11-01",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.set_budget_line(store, ACTOR, grant["id"], category="staffing", allocated_cents=60_000)
    expense = funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="staffing",
        amount_cents=50_000,
        spent_on="2026-03-01",
        description="March payroll",
    )
    march = funding.get_grant(store, grant["id"], as_of="2026-03-31")
    assert march["spent_cents"] == 50_000
    assert march["remaining_cents"] == 50_000

    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="voided_on cannot be in the future"):
        funding.void_expense(store, ACTOR, expense["id"], reason="duplicate", voided_on=future)
    with pytest.raises(ValidationError, match="voided_on cannot be before spent_on"):
        funding.void_expense(
            store, ACTOR, expense["id"], reason="duplicate", voided_on="2026-02-01"
        )
    assert funding.get_grant(store, grant["id"])["spent_cents"] == 50_000

    voided = funding.void_expense(
        store, ACTOR, expense["id"], reason="duplicate", voided_on="2026-04-10"
    )
    assert voided["voided_on"] == "2026-04-10"

    march = funding.get_grant(store, grant["id"], as_of="2026-03-31")
    assert march["spent_cents"] == 50_000
    assert march["remaining_cents"] == 50_000
    assert march["expense_count"] == 1
    assert march["budget_lines"][0]["spent_cents"] == 50_000
    assert march["budget_lines"][0]["remaining_cents"] == 10_000

    april = funding.get_grant(store, grant["id"], as_of="2026-04-30")
    assert april["spent_cents"] == 0
    assert april["remaining_cents"] == 100_000
    assert april["expense_count"] == 0
    assert april["budget_lines"][0]["remaining_cents"] == 60_000
