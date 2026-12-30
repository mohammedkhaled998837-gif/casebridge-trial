"""Money-seven case 3, claim lifecycle: happened steps are not future.

Hand totals: travel 30 km at 50 cents = 1500 plus 250 other = 1750
cents; a client expense of 40.00 is 4000 cents. Submitting or
deciding either claim tomorrow, or dating the expense itself
tomorrow, must be refused by name and record nothing; the same steps
on past days then succeed.
"""

from datetime import date, timedelta

import pytest

from casebridge import disbursements, travel
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_person


def _tomorrow():
    return (date.today() + timedelta(days=1)).isoformat()


def test_future_travel_submit_and_decide_refused(clinic):
    store = clinic["store"]
    made = travel.add_claim(
        store,
        ACTOR,
        reference="TRV-DATES",
        staff_id=clinic["attorney"]["id"],
        purpose="Court duty",
        destination="County court",
        travelled_on="2026-12-01",
        mode="car",
        distance_km=30,
        rate_cents_per_km=50,
        other_costs_cents=250,
    )
    assert made["total_cents"] == 1750
    with pytest.raises(ValidationError, match="future"):
        travel.submit_claim(store, ACTOR, made["id"], on=_tomorrow())
    assert travel.list_claims(store)[0]["status"] == "draft"
    travel.submit_claim(store, ACTOR, made["id"], on="2026-12-02")
    with pytest.raises(ValidationError, match="future"):
        travel.decide_claim(
            store,
            ACTOR,
            made["id"],
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
            on=_tomorrow(),
        )
    assert travel.list_claims(store)[0]["status"] == "submitted"
    decided = travel.decide_claim(
        store,
        ACTOR,
        made["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-12-05",
    )
    assert decided["status"] == "approved" and decided["total_cents"] == 1750


def test_future_expense_date_and_decision_refused(clinic):
    store = clinic["store"]
    person = make_person(store)
    with pytest.raises(ValidationError, match="future"):
        disbursements.submit_expense_claim(
            store,
            ACTOR,
            person_id=person["id"],
            description="Train fare",
            amount_cents=4_000,
            expense_on=_tomorrow(),
            choices=CHOICES,
            receipt_ref="TKT-1",
        )
    assert disbursements.list_expense_claims(store) == []
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        description="Train fare",
        amount_cents=4_000,
        expense_on="2026-12-20",
        choices=CHOICES,
        receipt_ref="TKT-1",
    )
    assert claim["amount_cents"] == 4_000
    with pytest.raises(ValidationError, match="future"):
        disbursements.decide_expense_claim(
            store,
            ACTOR,
            claim["id"],
            decision="approved",
            decided_by_staff_id=clinic["supervisor"]["id"],
            choices=CHOICES,
            on=_tomorrow(),
        )
    assert disbursements.list_expense_claims(store)[0]["status"] == "submitted"
    approved = disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-12-22",
    )
    assert approved["status"] == "approved"
