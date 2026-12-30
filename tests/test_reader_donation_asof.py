"""Appeal and pledge totals as of a past day keep that day's money.

Hand calculation: a January gift of 60000 is refunded in April and
a February gift of 40000 arrives later, with 1000 pledge
instalments in January and February. As of 31 January the appeal
has received 60000 + 1000 = 61000 in 2 gifts and the pledge has
been paid 1000; the February money is not January's and the April
refund does not rewrite January. As of 30 April the appeal has
received 40000 + 1000 + 1000 = 42000 in 3 gifts, 60000 refunded,
and the pledge has been paid 2000. The appeal and pledge lines
must agree with the report totals they sit in.
"""

from casebridge import donations
from tests.conftest import ACTOR


def test_appeal_and_pledge_totals_as_of_past_day(clinic):
    store = clinic["store"]
    appeal = donations.add_appeal(
        store,
        ACTOR,
        code="W26",
        title="Winter appeal",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        target_cents=100_000,
    )
    donations.transition_appeal(store, ACTOR, appeal["id"], to_status="active", on="2026-01-01")
    donor = donations.add_donor(store, ACTOR, name="Pat Donor")
    pledge = donations.add_pledge(
        store,
        ACTOR,
        donor_id=donor["id"],
        amount_cents=1_000,
        frequency="monthly",
        starts_on="2026-01-01",
        appeal_id=appeal["id"],
    )
    big = donations.record_donation(
        store,
        ACTOR,
        amount_cents=60_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        appeal_id=appeal["id"],
        reference="D-1",
    )
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-01-10", pledge_id=pledge["id"]
    )
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=40_000,
        received_on="2026-02-10",
        donor_id=donor["id"],
        appeal_id=appeal["id"],
        reference="D-3",
    )
    donations.record_donation(
        store, ACTOR, amount_cents=1_000, received_on="2026-02-10", pledge_id=pledge["id"]
    )
    donations.transition_donation(
        store, ACTOR, big["id"], to_status="refunded", on="2026-04-10", reason="cheque returned"
    )

    january = donations.donations_report(store, as_of="2026-01-31", thank_target_days=None)
    assert january["totals"]["received_cents"] == 61_000
    assert january["appeals"][0]["received_cents"] == 61_000
    assert january["appeals"][0]["donation_count"] == 2
    assert donations.list_pledges(store, as_of="2026-01-31")[0]["paid_cents"] == 1_000

    april = donations.donations_report(store, as_of="2026-04-30", thank_target_days=None)
    assert april["totals"]["received_cents"] == 42_000
    assert april["totals"]["refunded_cents"] == 60_000
    assert april["appeals"][0]["received_cents"] == 42_000
    assert april["appeals"][0]["donation_count"] == 3
    assert donations.list_pledges(store, as_of="2026-04-30")[0]["paid_cents"] == 2_000
