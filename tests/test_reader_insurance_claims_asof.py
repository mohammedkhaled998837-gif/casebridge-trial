"""Insurance claims as of a past day keep that day's money.

Hand calculation: a claim reported 2026-03-10 for 100000 cents is
settled 2026-04-10 for 80000, and a second claim is reported
2026-04-05 for 50000. As of 2026-03-31 only the first claim exists
and it is still open and unsettled, so claimed is 100000, settled
is 0 and open claims is 1. As of 2026-04-30 claimed is
100000 + 50000 = 150000, settled is 80000 and the April claim is
the one still open.
"""

from casebridge import insurance
from tests.conftest import ACTOR


def test_insurance_report_as_of_keeps_earlier_month(clinic):
    store = clinic["store"]
    policy = insurance.add_policy(
        store,
        ACTOR,
        insurer="Harbor Mutual",
        policy_ref="PI-2026",
        cover_type="professional_indemnity",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        premium_cents=240_000,
        excess_cents=50_000,
        coverage_cents=100_000_000,
        owner_staff_id=clinic["supervisor"]["id"],
    )
    insurance.transition_policy(store, ACTOR, policy["id"], to_status="active", on="2026-01-01")
    march = insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-1",
        title="March claim",
        incident_on="2026-03-05",
        reported_on="2026-03-10",
        amount_claimed_cents=100_000,
    )
    insurance.transition_claim(
        store, ACTOR, march["id"], to_status="approved", on="2026-03-20", decision_note="ok"
    )
    insurance.transition_claim(
        store, ACTOR, march["id"], to_status="settled", on="2026-04-10", amount_settled_cents=80_000
    )
    insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-2",
        title="April claim",
        incident_on="2026-04-02",
        reported_on="2026-04-05",
        amount_claimed_cents=50_000,
    )

    march_report = insurance.insurance_report(store, as_of="2026-03-31")
    assert march_report["totals"]["claimed_cents"] == 100_000
    assert march_report["totals"]["settled_cents"] == 0
    assert march_report["totals"]["open_claims"] == 1
    march_policy = march_report["policies"][0]
    assert march_policy["claimed_cents"] == 100_000
    assert march_policy["settled_cents"] == 0
    assert march_policy["open_claims"] == 1
    assert [claim["claim_ref"] for claim in march_policy["claims"]] == ["CL-1"]
    assert march_policy["claims"][0]["amount_settled_cents"] is None
    assert march_policy["claims"][0]["settled_on"] is None

    april_report = insurance.insurance_report(store, as_of="2026-04-30")
    assert april_report["totals"]["claimed_cents"] == 150_000
    assert april_report["totals"]["settled_cents"] == 80_000
    assert april_report["totals"]["open_claims"] == 1
    april_policy = april_report["policies"][0]
    assert april_policy["claimed_cents"] == 150_000
    assert april_policy["settled_cents"] == 80_000
    assert april_policy["open_claims"] == 1
    assert len(april_policy["claims"]) == 2
