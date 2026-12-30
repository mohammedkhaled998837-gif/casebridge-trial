"""Money-seven case 3, the payments the first pass missed.

Hand totals: a 120.00 disbursement approved 2026-01-12 cannot be
paid tomorrow, and once paid 2026-01-15 a 50.00 recovery dated
tomorrow leaves outstanding at 12000, not 7000. A 40.00 client
expense and a Gift Aid payment likewise cannot be dated tomorrow:
money that has not moved yet is not paid.
"""

from datetime import date, timedelta

import pytest

from casebridge import disbursements, donations, gift_aid
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter

FUTURE = (date.today() + timedelta(days=30)).isoformat()


def test_future_disbursement_payment_and_recovery_refused(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court filing fee",
        amount_cents=12_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-01-10",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-12",
    )
    with pytest.raises(ValidationError, match="future"):
        disbursements.pay_disbursement(store, ACTOR, item["id"], on=FUTURE)
    paid = disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-15")
    assert paid["outstanding_cents"] == 12_000
    with pytest.raises(ValidationError, match="future"):
        disbursements.record_recovery(store, ACTOR, item["id"], amount_cents=5_000, on=FUTURE)
    listed = disbursements.list_disbursements(store, matter_id=matter["id"])
    assert listed[0]["outstanding_cents"] == 12_000
    assert listed[0]["recovered_cents"] == 0


def test_future_expense_and_gift_aid_payments_refused(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Train fare to hearing",
        amount_cents=4_000,
        expense_on="2026-01-20",
        choices=CHOICES,
        receipt_ref="TKT-99",
    )
    disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-22",
    )
    with pytest.raises(ValidationError, match="future"):
        disbursements.pay_expense_claim(store, ACTOR, claim["id"], on=FUTURE)

    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=10_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    ga = gift_aid.create_claim(
        store, ACTOR, reference="GA-FUTURE", period_start="2026-01-01", period_end="2026-01-31"
    )
    gift_aid.submit_claim(store, ACTOR, ga["id"], submitted_on="2026-02-01")
    with pytest.raises(ValidationError, match="future"):
        gift_aid.record_payment(store, ACTOR, ga["id"], paid_cents=2_500, paid_on=FUTURE)
    listed = gift_aid.list_claims(store)
    assert listed[0]["paid_cents"] == 0
    assert listed[0]["status"] == "submitted"
