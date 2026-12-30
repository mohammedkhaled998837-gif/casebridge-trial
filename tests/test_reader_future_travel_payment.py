"""Money-seven case 3, travel claims: money not yet moved is not paid.

Hand total: 40 km at 45 cents = 1800, plus 600 other = 2400 cents.
Paying that claim tomorrow must be refused by name and leave it
approved and unpaid; paying it on a past day then succeeds once.
"""

from datetime import date, timedelta

import pytest

from casebridge import travel
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_travel_payment_refused_by_name(clinic):
    store = clinic["store"]
    made = travel.add_claim(
        store,
        ACTOR,
        reference="TRV-FUTURE",
        staff_id=clinic["attorney"]["id"],
        purpose="Court duty solicitor cover",
        destination="County court",
        travelled_on="2026-12-01",
        mode="car",
        distance_km=40,
        rate_cents_per_km=45,
        other_costs_cents=600,
    )
    assert made["total_cents"] == 2400
    travel.submit_claim(store, ACTOR, made["id"], on="2026-12-02")
    travel.decide_claim(
        store,
        ACTOR,
        made["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-12-05",
    )
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    with pytest.raises(ValidationError, match="future"):
        travel.pay_claim(store, ACTOR, made["id"], on=tomorrow)
    listed = travel.list_claims(store)
    assert listed[0]["status"] == "approved"
    assert not listed[0]["paid_on"]
    paid = travel.pay_claim(store, ACTOR, made["id"], on="2026-12-20")
    assert paid["status"] == "paid" and paid["paid_on"] == "2026-12-20"
