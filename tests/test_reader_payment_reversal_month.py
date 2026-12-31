"""A reversed payment keeps its month (money-seven case 5).

Hand calculation: a 48.00 disbursement paid 2026-11-10 and reversed
2026-12-05 was paid in November, so November's report still shows
paid_cents=4800 and approved_unpaid_cents=0 after the reversal;
December's report shows paid_cents=0 and approved_unpaid_cents=4800.
A 12.50 client expense paid 2026-11-12 and reversed 2026-12-06
behaves the same: expense_paid_cents 1250 in November, 0 in
December, expense_approved_unpaid_cents 0 then 1250.
"""

import pytest

from casebridge import disbursements
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter


def test_reversal_does_not_rewrite_payment_month(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court fee",
        amount_cents=4800,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-11-02",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-11-03",
    )
    disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-11-10")
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Bus fare",
        amount_cents=1250,
        expense_on="2026-11-04",
        choices=CHOICES,
    )
    disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-11-05",
    )
    disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-11-12")

    with pytest.raises(ValidationError):
        disbursements.reverse_disbursement_payment(
            store, ACTOR, item["id"], reason="wrong account", on="2026-11-09"
        )
    disbursements.reverse_disbursement_payment(
        store, ACTOR, item["id"], reason="wrong account", on="2026-12-05"
    )
    disbursements.reverse_expense_payment(
        store, ACTOR, claim["id"], reason="wrong account", on="2026-12-06"
    )

    november = disbursements.disbursements_report(store, as_of="2026-11-30")["totals"]
    assert november["paid_cents"] == 4800
    assert november["approved_unpaid_cents"] == 0
    assert november["expense_paid_cents"] == 1250
    assert november["expense_approved_unpaid_cents"] == 0
    december = disbursements.disbursements_report(store, as_of="2026-12-31")["totals"]
    assert december["paid_cents"] == 0
    assert december["approved_unpaid_cents"] == 4800
    assert december["expense_paid_cents"] == 0
    assert december["expense_approved_unpaid_cents"] == 1250

    # Paying again after the reversal records the new payment day.
    repaid = disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-12-20")
    assert repaid["status"] == "paid"
    assert repaid["payment_reversed_on"] is None
    disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-12-21")
    for day, expected in (("2026-11-30", november), ("2026-12-10", december)):
        assert disbursements.disbursements_report(store, as_of=day)["totals"] == expected
