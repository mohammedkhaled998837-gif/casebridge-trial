"""Future-dated insurance movements must not move today's money.

Hand calculation: one claim is 612.40 (61240 cents). Settling it for
525.25 (52525 cents) leaves an 87.15 (8715 cents) difference. Every
future-dated refusal below must leave those totals untouched; the
policy period itself is a plan and may extend into the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import insurance
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_insurance_movements_refused_by_name(clinic):
    store = clinic["store"]
    policy = insurance.add_policy(
        store,
        ACTOR,
        insurer="Harbor Mutual",
        policy_ref="PI-FUTURE",
        cover_type="professional_indemnity",
        starts_on="2026-01-01",
        ends_on="2027-12-31",
        premium_cents=240_000,
        excess_cents=50_000,
        coverage_cents=100_000_000,
        owner_staff_id=clinic["supervisor"]["id"],
    )
    insurance.transition_policy(store, ACTOR, policy["id"], to_status="active", on="2026-01-01")

    with pytest.raises(ValidationError, match="incident_on cannot be in the future"):
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-FUTURE-INCIDENT",
            title="Future incident",
            incident_on=FUTURE,
            reported_on=FUTURE,
            amount_claimed_cents=61_240,
        )
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-FUTURE-REPORT",
            title="Future report",
            incident_on="2026-12-20",
            reported_on=FUTURE,
            amount_claimed_cents=61_240,
        )
    assert insurance.list_claims(store) == []

    claim = insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-PAST",
        title="Past incident",
        incident_on="2026-12-20",
        reported_on="2026-12-21",
        amount_claimed_cents=61_240,
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        insurance.transition_claim(
            store, ACTOR, claim["id"], to_status="approved", on=FUTURE, decision_note="accepted"
        )
    assert insurance.list_claims(store)[0]["status"] == "reported"

    insurance.transition_claim(
        store, ACTOR, claim["id"], to_status="approved", on="2026-12-22", decision_note="accepted"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        insurance.transition_claim(
            store, ACTOR, claim["id"], to_status="settled", on=FUTURE, amount_settled_cents=52_525
        )
    unchanged = insurance.list_claims(store)[0]
    assert unchanged["status"] == "approved"
    assert unchanged["amount_settled_cents"] is None
    assert unchanged["settled_on"] is None

    settled = insurance.transition_claim(
        store,
        ACTOR,
        claim["id"],
        to_status="settled",
        on=date.today().isoformat(),
        amount_settled_cents=52_525,
    )
    assert settled["status"] == "settled"
    assert settled["amount_claimed_cents"] - settled["amount_settled_cents"] == 8_715
    listed_policy = insurance.list_policies(store)[0]
    assert listed_policy["claimed_cents"] == 61_240
    assert listed_policy["settled_cents"] == 52_525

    renewal = insurance.renew_policy(
        store, ACTOR, policy["id"], policy_ref="PI-NEXT", starts_on=FUTURE, ends_on="2027-12-31"
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        insurance.transition_policy(store, ACTOR, renewal["id"], to_status="active", on=FUTURE)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        insurance.transition_policy(
            store, ACTOR, policy["id"], to_status="cancelled", on=FUTURE, note="switching insurer"
        )
    statuses = {p["policy_ref"]: p["status"] for p in insurance.list_policies(store)}
    assert statuses == {"PI-FUTURE": "active", "PI-NEXT": "draft"}
