"""Paying or deciding again cannot predate the reversal it follows.

Hand calculation: a 48.00 disbursement paid 2026-11-10 and reversed
2026-12-05 stands approved-unpaid in December (paid_cents 0,
approved_unpaid_cents 4800). Paying it again dated 2026-11-20 --
before the money came back -- used to clear the reversal and
rewrite December to paid_cents 4800; it is now refused by name
with nothing recorded, and paying on the reversal day itself
records paid_cents 4800. A 12.50 client expense paid 2026-11-12
and reversed 2026-12-06 behaves the same. A decision reversed
2026-12-05 likewise cannot be re-decided dated 2026-11-20, when
the reversed decision still stood; deciding on 2026-12-05 records.
"""

import pytest

from casebridge import disbursements, expense_claims
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter


def test_repay_before_payment_reversal_refused(clinic):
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
    disbursements.reverse_disbursement_payment(
        store, ACTOR, item["id"], reason="wrong account", on="2026-12-05"
    )
    disbursements.reverse_expense_payment(
        store, ACTOR, claim["id"], reason="wrong account", on="2026-12-06"
    )

    with pytest.raises(ValidationError, match="payment reversal"):
        disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-11-20")
    with pytest.raises(ValidationError, match="payment reversal"):
        disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-11-20")

    december = disbursements.disbursements_report(store, as_of="2026-12-31")["totals"]
    assert december["paid_cents"] == 0
    assert december["approved_unpaid_cents"] == 4800
    assert december["expense_paid_cents"] == 0
    assert december["expense_approved_unpaid_cents"] == 1250

    repaid = disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-12-05")
    assert repaid["status"] == "paid"
    assert repaid["paid_on"] == "2026-12-05"
    repaid_claim = disbursements.pay_expense_claim(store, ACTOR, claim["id"], on="2026-12-06")
    assert repaid_claim["status"] == "paid"
    assert repaid_claim["paid_on"] == "2026-12-06"
    december = disbursements.disbursements_report(store, as_of="2026-12-31")["totals"]
    assert december["paid_cents"] == 4800
    assert december["expense_paid_cents"] == 1250


def test_redecide_before_decision_reversal_refused(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Expert report",
        amount_cents=9000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="expert_report",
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
    disbursements.reverse_disbursement_decision(
        store, ACTOR, item["id"], reason="wrong amount", on="2026-12-05"
    )
    expense_claims.reverse_expense_decision(
        store, ACTOR, claim["id"], reason="wrong amount", on="2026-12-05"
    )

    with pytest.raises(ValidationError, match="decision reversal"):
        disbursements.decide_disbursement(
            store,
            ACTOR,
            item["id"],
            decision="rejected",
            decided_by_staff_id=clinic["supervisor"]["id"],
            choices=CHOICES,
            on="2026-11-20",
            note="not needed",
        )
    with pytest.raises(ValidationError, match="decision reversal"):
        disbursements.decide_expense_claim(
            store,
            ACTOR,
            claim["id"],
            decision="rejected",
            decided_by_staff_id=clinic["supervisor"]["id"],
            choices=CHOICES,
            on="2026-11-20",
            note="not needed",
        )

    november = disbursements.disbursements_report(store, as_of="2026-11-30")["totals"]
    assert november["approved_unpaid_cents"] == 9000
    assert november["expense_approved_unpaid_cents"] == 1250

    decided = disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-12-05",
    )
    assert decided["status"] == "approved"
    assert decided["decided_on"] == "2026-12-05"
    decided_claim = disbursements.decide_expense_claim(
        store,
        ACTOR,
        claim["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-12-05",
    )
    assert decided_claim["status"] == "approved"
    assert decided_claim["decided_on"] == "2026-12-05"
