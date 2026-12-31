"""Past-day Gift Aid report keeps that day's money (money case 11).

Hand numbers: declared gifts 10000 (10 Jan) + 4002 (20 Jan) = 14002,
reclaim 25% = 2500 + 1001 = 3501. Claim submitted 1 Feb, paid in
full 3501 on 15 Apr. An unclaimed declared gift of 8000 on 5 Feb
(reclaim 2000) and one of 6000 on 10 Mar (reclaim 1500) refunded
20 Apr. March's report must stay submitted / paid 0 / outstanding
3501 after the April payment, with unclaimed 8000 + 6000 = 14000
(reclaim 3500); January's report is a draft with nothing paid.
"""

from casebridge import donations, gift_aid
from tests.conftest import ACTOR


def test_gift_aid_report_as_of_past_day(clinic, desk_on):
    store = clinic["store"]
    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    for amount, received in ((10_000, "2026-01-10"), (4_002, "2026-01-20")):
        donations.record_donation(
            store,
            ACTOR,
            amount_cents=amount,
            received_on=received,
            donor_id=donor["id"],
            gift_aid_declared=True,
        )
    desk_on("2026-01-31")
    claim = gift_aid.create_claim(
        store, ACTOR, reference="GA-1", period_start="2026-01-01", period_end="2026-01-31"
    )
    assert claim["reclaim_total_cents"] == 3_501
    desk_on("2026-04-30")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=8_000,
        received_on="2026-02-05",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    march_gift = donations.record_donation(
        store,
        ACTOR,
        amount_cents=6_000,
        received_on="2026-03-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-02-01")
    gift_aid.record_payment(store, ACTOR, claim["id"], paid_cents=3_501, paid_on="2026-04-15")
    donations.transition_donation(
        store, ACTOR, march_gift["id"], to_status="refunded", on="2026-04-20", reason="donor asked"
    )

    january = gift_aid.gift_aid_report(store, as_of="2026-01-31")
    assert january["claims"][0]["status"] == "draft"
    assert january["claims"][0]["paid_cents"] == 0
    assert january["claims"][0]["outstanding_cents"] == 0
    assert january["totals"]["reclaim_paid_cents"] == 0
    assert len(january["drafts"]) == 1
    assert january["awaiting_payment"] == []

    march = gift_aid.gift_aid_report(store, as_of="2026-03-31")
    assert march["claims"][0]["status"] == "submitted"
    assert march["claims"][0]["paid_cents"] == 0
    assert march["claims"][0]["outstanding_cents"] == 3_501
    assert march["totals"]["reclaim_paid_cents"] == 0
    assert march["totals"]["reclaim_outstanding_cents"] == 3_501
    assert march["unclaimed"] == {
        "donations": 2,
        "donation_total_cents": 14_000,
        "reclaim_available_cents": 3_500,
    }

    april = gift_aid.gift_aid_report(store, as_of="2026-04-30")
    assert april["claims"][0]["status"] == "paid"
    assert april["claims"][0]["paid_cents"] == 3_501
    assert april["claims"][0]["outstanding_cents"] == 0
    assert april["unclaimed"] == {
        "donations": 1,
        "donation_total_cents": 8_000,
        "reclaim_available_cents": 2_000,
    }
