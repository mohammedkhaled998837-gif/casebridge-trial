"""A write-off is a dated movement: earlier months keep their totals.

Hand numbers: one disbursement of 12,000 cents paid 2026-01-15 and
written off 2026-04-10, plus one approved unpaid disbursement of
7,000 cents written off the same day. As of 2026-03-31 the first is
still paid with 12,000 outstanding and the second is approved unpaid
7,000; nothing is written off yet. As of 2026-04-10 both are written
off: outstanding 0, approved unpaid 0, written off 19,000.
"""

from casebridge import disbursements
from tests.conftest import ACTOR, CHOICES, make_matter


def _item(clinic, matter, amount_cents, *, pay):
    store = clinic["store"]
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court filing fee",
        amount_cents=amount_cents,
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
    if pay:
        disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-15")
    return item


def test_write_off_does_not_rewrite_earlier_month(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    paid = _item(clinic, matter, 12_000, pay=True)
    unpaid = _item(clinic, matter, 7_000, pay=False)
    for item in (paid, unpaid):
        disbursements.write_off_disbursement(
            store,
            ACTOR,
            item["id"],
            approved_by_staff_id=clinic["supervisor"]["id"],
            reason="unrecoverable",
            on="2026-04-10",
        )

    march = disbursements.matter_cost_summary(store, matter_id=matter["id"], as_of="2026-03-31")
    assert march["totals"]["paid_cents"] == 12_000
    assert march["totals"]["outstanding_cents"] == 12_000
    assert march["totals"]["approved_unpaid_cents"] == 7_000
    assert march["totals"]["written_off_cents"] == 0

    april = disbursements.matter_cost_summary(store, matter_id=matter["id"], as_of="2026-04-10")
    assert april["totals"]["outstanding_cents"] == 0
    assert april["totals"]["approved_unpaid_cents"] == 0
    assert april["totals"]["written_off_cents"] == 19_000
