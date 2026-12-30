"""Custom budget categories must vire like built-in ones.

Hand calculation: grant 100000 cents. ``legal_fees`` (the clinic's
own category, accepted by budget lines and expenses) holds 70000 and
``travel`` 30000. Spending 20000 on legal fees leaves 50000 unspent,
so viring 10000 to travel leaves legal_fees 60000, travel 40000,
total still 100000. Viring into a new custom category works too.
"""

import pytest

from casebridge import funding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_custom_category_virement(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        amount_cents=100_000,
        funder="City Foundation",
        currency="EGP",
        reference="CF-2026-1",
        applied_on="2025-11-01",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        reporting_due_on="2026-07-15",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    funding.set_budget_line(
        store, ACTOR, grant["id"], category="legal_fees", allocated_cents=70_000
    )
    funding.set_budget_line(store, ACTOR, grant["id"], category="travel", allocated_cents=30_000)
    funding.add_expense(
        store,
        ACTOR,
        grant["id"],
        category="legal_fees",
        amount_cents=20_000,
        spent_on="2026-03-01",
        description="counsel",
    )
    detail = funding.vire_budget(
        store,
        ACTOR,
        grant["id"],
        from_category="legal_fees",
        to_category="travel",
        amount_cents=10_000,
        reason="underspend",
    )
    lines = {line["category"]: line["allocated_cents"] for line in detail["budget_lines"]}
    assert lines == {"legal_fees": 60_000, "travel": 40_000}
    assert detail["allocated_cents"] == 100_000

    detail = funding.vire_budget(
        store,
        ACTOR,
        grant["id"],
        from_category="travel",
        to_category="court_fees",
        amount_cents=5_000,
        reason="filing fees",
    )
    lines = {line["category"]: line["allocated_cents"] for line in detail["budget_lines"]}
    assert lines == {"court_fees": 5_000, "legal_fees": 60_000, "travel": 35_000}

    with pytest.raises(ValidationError, match="from_category"):
        funding.vire_budget(
            store,
            ACTOR,
            grant["id"],
            from_category="Legal Fees",
            to_category="travel",
            amount_cents=1_000,
            reason="bad name",
        )
