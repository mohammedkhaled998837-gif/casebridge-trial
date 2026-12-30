"""Reader: an insurance claim that already happened cannot be dated tomorrow.

Hand numbers: a claim of 612.35 reported ten days ago and settled
yesterday for 525.25 leaves claimed_cents 61235 and settled_cents
52525 on the policy. The same claim with a future incident or
report date, and a settlement dated in the future, must be refused
by field name and record nothing (money-seven case 3).
"""

from datetime import date, timedelta

import pytest

from casebridge import insurance
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_insurance_claim_and_settlement_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    policy = insurance.add_policy(
        store,
        ACTOR,
        insurer="Harbor Mutual",
        policy_ref="PI-READER",
        cover_type="professional_indemnity",
        starts_on=(today - timedelta(days=365)).isoformat(),
        ends_on=(today + timedelta(days=365)).isoformat(),
        premium_cents=240_000,
        excess_cents=50_000,
        coverage_cents=100_000_000,
    )
    insurance.transition_policy(
        store, ACTOR, policy["id"], to_status="active", on=(today - timedelta(days=365)).isoformat()
    )
    with pytest.raises(ValidationError, match="incident_on cannot be in the future"):
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-F1",
            title="Future incident",
            incident_on=future,
            reported_on=future,
            amount_claimed_cents=61_235,
        )
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-F2",
            title="Future report",
            incident_on=(today - timedelta(days=10)).isoformat(),
            reported_on=future,
            amount_claimed_cents=61_235,
        )
    assert insurance.list_claims(store) == []

    claim = insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-1",
        title="Missed filing allegation",
        incident_on=(today - timedelta(days=10)).isoformat(),
        reported_on=(today - timedelta(days=9)).isoformat(),
        amount_claimed_cents=61_235,
    )
    insurance.transition_claim(
        store,
        ACTOR,
        claim["id"],
        to_status="approved",
        on=(today - timedelta(days=5)).isoformat(),
        decision_note="Insurer accepted notification",
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        insurance.transition_claim(
            store, ACTOR, claim["id"], to_status="settled", on=future, amount_settled_cents=52_525
        )
    detail = insurance.list_policies(store)[0]
    assert detail["claimed_cents"] == 61_235
    assert detail["settled_cents"] == 0

    settled = insurance.transition_claim(
        store,
        ACTOR,
        claim["id"],
        to_status="settled",
        on=(today - timedelta(days=1)).isoformat(),
        amount_settled_cents=52_525,
    )
    assert settled["status"] == "settled"
    detail = insurance.list_policies(store)[0]
    assert detail["claimed_cents"] == 61_235
    assert detail["settled_cents"] == 52_525
