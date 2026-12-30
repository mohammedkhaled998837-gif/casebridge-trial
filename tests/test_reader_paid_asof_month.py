"""A payment dated next month does not rewrite this month (money case 8).

Hand calculation: a 48.00 disbursement approved 2026-03-03 and paid
2026-04-10, and a 12.50 client expense approved 2026-03-05 and paid
2026-04-12, were both approved-unpaid on 2026-03-31, so March's
report shows paid 0 and approved-unpaid 4800 / 1250. April's report
shows paid 4800 / 1250 and approved-unpaid 0. A second expense
decided and paid in April still read submitted in March.
"""

from casebridge import disbursements
from tests.conftest import ACTOR, CHOICES, make_matter


def test_april_payment_does_not_rewrite_march(clinic):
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
        incurred_on="2026-03-02",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-03-03",
    )
    disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-04-10")
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Bus fare",
        amount_cents=1250,
        expense_on="2026-03-04",
        choices=CHOICES,
    )
    disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-03-05",
    )
    disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-04-12")
    late = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Train fare",
        amount_cents=900,
        expense_on="2026-03-20",
        choices=CHOICES,
    )
    disbursements.decide_expense_claim(
        store,
        ACTOR,
        late["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-04-02",
    )
    disbursements.pay_expense_claim(store, ACTOR, late["id"], on="2026-04-15")

    march = disbursements.disbursements_report(store, as_of="2026-03-31")["totals"]
    assert march["paid_cents"] == 0
    assert march["approved_unpaid_cents"] == 4800
    assert march["expense_paid_cents"] == 0
    assert march["expense_approved_unpaid_cents"] == 1250
    assert march["expense_awaiting_decision"] == 1
    march_items = disbursements.list_disbursements(store, as_of="2026-03-31")
    assert [(i["status"], i["paid_on"]) for i in march_items] == [("approved", None)]
    march_claims = disbursements.list_expense_claims(store, as_of="2026-03-31")
    assert [(c["status"], c["paid_on"]) for c in march_claims] == [
        ("approved", None),
        ("submitted", None),
    ]

    april = disbursements.disbursements_report(store, as_of="2026-04-30")["totals"]
    assert april["paid_cents"] == 4800
    assert april["approved_unpaid_cents"] == 0
    assert april["expense_paid_cents"] == 2150
    assert april["expense_approved_unpaid_cents"] == 0
