"""Gift Aid: look-alike claim reference and future submission refused.

Hand totals: a declared 100.00 donation reclaims 25.00 (2500 cents);
a declared 40.00 donation reclaims 10.00 (1000 cents). The same claim
reference copied with full-width letters is the same claim, so the
second claim must be refused and only one claim may exist. A claim
submitted with a future date has not happened yet, so it is refused
by field name and the claim stays a draft.
"""

from datetime import date, timedelta

import pytest

from casebridge import donations, gift_aid
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR


def test_lookalike_reference_and_future_submit_refused(clinic):
    store = clinic["store"]
    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=10_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    claim = gift_aid.create_claim(
        store, ACTOR, reference="GA-75", period_start="2026-01-01", period_end="2026-01-31"
    )
    assert claim["reclaim_total_cents"] == 2_500

    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="submitted_on cannot be in the future"):
        gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on=future)
    assert gift_aid.list_claims(store)[0]["status"] == "draft"

    donations.record_donation(
        store,
        ACTOR,
        amount_cents=4_000,
        received_on="2026-02-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    with pytest.raises(RuleError, match="already exists"):
        gift_aid.create_claim(
            store, ACTOR, reference="ＧＡ-75", period_start="2026-02-01", period_end="2026-02-28"
        )
    claims = gift_aid.list_claims(store)
    assert len(claims) == 1
    assert claims[0]["reclaim_total_cents"] == 2_500

    submitted = gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-02-01")
    assert submitted["status"] == "submitted"
