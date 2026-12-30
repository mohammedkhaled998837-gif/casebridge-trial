"""A decision reversed next month does not rewrite this month (money case 8).

Hand calculation: a 100.00 disbursement approved 2026-03-03 and a
40.00 client expense approved 2026-03-05 were committed and
approved-unpaid on 2026-03-31, with nothing awaiting decision.
Reversing both decisions on 2026-04-10 must leave March exactly
so, while April reads both awaiting decision with committed 0.
A future reversal day, or one before the decision, is refused by
name and records nothing.
"""

from datetime import date, timedelta

import pytest

from casebridge import disbursements, expense_claims
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter


def test_april_decision_reversal_does_not_rewrite_march(clinic):
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court fee",
        amount_cents=10000,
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
    claim = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="Bus fare",
        amount_cents=4000,
        expense_on="2026-03-04",
        receipt_ref="R1",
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

    future = (date.today() + timedelta(days=9)).isoformat()
    with pytest.raises(ValidationError, match="on"):
        disbursements.reverse_disbursement_decision(
            store, ACTOR, item["id"], reason="recheck", on=future
        )
    with pytest.raises(ValidationError, match="precede the decision"):
        expense_claims.reverse_expense_decision(
            store, ACTOR, claim["id"], reason="recheck", on="2026-03-01"
        )
    assert disbursements.list_disbursements(store)[0]["status"] == "approved"
    assert disbursements.list_expense_claims(store)[0]["status"] == "approved"

    disbursements.reverse_disbursement_decision(
        store, ACTOR, item["id"], reason="recheck", on="2026-04-10"
    )
    expense_claims.reverse_expense_decision(
        store, ACTOR, claim["id"], reason="recheck", on="2026-04-10"
    )

    march = disbursements.disbursements_report(store, as_of="2026-03-31")["totals"]
    assert march["committed_cents"] == 10000
    assert march["approved_unpaid_cents"] == 10000
    assert march["awaiting_decision"] == 0
    assert march["expense_approved_unpaid_cents"] == 4000
    assert march["expense_awaiting_decision"] == 0

    april = disbursements.disbursements_report(store, as_of="2026-04-30")["totals"]
    assert april["committed_cents"] == 0
    assert april["approved_unpaid_cents"] == 0
    assert april["awaiting_decision"] == 1
    assert april["expense_approved_unpaid_cents"] == 0
    assert april["expense_awaiting_decision"] == 1

    # Deciding again after the reversal stands from its own day;
    # March still shows the first approval.
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-04-20",
    )
    march = disbursements.disbursements_report(store, as_of="2026-03-31")["totals"]
    assert march["committed_cents"] == 10000
    assert march["approved_unpaid_cents"] == 10000
    april = disbursements.disbursements_report(store, as_of="2026-04-30")["totals"]
    assert april["committed_cents"] == 10000
    assert april["awaiting_decision"] == 0
