"""A Gift Aid claim period that has not ended cannot batch donations.

Hand calculation: one declared donation of 20,000 cents received
today reclaims 25% = 5,000 cents. A claim whose period ends 17 days
ahead must be refused naming period_end and record nothing, so the
donation stays claimable; the same claim ending today batches it
once: count 1, total 20,000, reclaim 5,000.
"""

from datetime import date, timedelta

import pytest

from casebridge import donations, gift_aid
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_period_end_refused_and_donation_stays_claimable(clinic):
    store = clinic["store"]
    today = date.today()
    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=20_000,
        received_on=today.isoformat(),
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    with pytest.raises(ValidationError, match="period_end cannot be in the future"):
        gift_aid.create_claim(
            store,
            ACTOR,
            reference="GA-FUTURE",
            period_start=today.isoformat(),
            period_end=(today + timedelta(days=17)).isoformat(),
        )
    assert gift_aid.list_claims(store) == []
    claim = gift_aid.create_claim(
        store,
        ACTOR,
        reference="GA-TODAY",
        period_start=today.isoformat(),
        period_end=today.isoformat(),
    )
    assert claim["donation_count"] == 1
    assert claim["donation_total_cents"] == 20_000
    assert claim["reclaim_total_cents"] == 5_000
