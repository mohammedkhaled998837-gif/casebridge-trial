"""Gift Aid claims: batching, derived reclaim, payment lifecycle."""

import pytest

from casebridge import donations, gift_aid
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _donor_with_gifts(store):
    donor = donations.add_donor(store, ACTOR, name="Pat Green")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=10_000,
        received_on="2026-01-10",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=4_002,
        received_on="2026-01-20",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    # Undeclared and out-of-period gifts stay out of a January claim.
    donations.record_donation(store, ACTOR, amount_cents=5_000, received_on="2026-01-15")
    donations.record_donation(
        store,
        ACTOR,
        amount_cents=8_000,
        received_on="2026-03-01",
        donor_id=donor["id"],
        gift_aid_declared=True,
    )
    return donor


def test_reclaim_derived_at_basic_rate():
    assert gift_aid.reclaim_for(10_000) == 2_500
    assert gift_aid.reclaim_for(4_002) == 1_001  # 1000.5 rounds up
    assert gift_aid.reclaim_for(1) == 0


def test_claim_batches_declared_donations_once(clinic):
    store = clinic["store"]
    _donor_with_gifts(store)
    claim = gift_aid.create_claim(
        store, ACTOR, reference="ga-2026-01", period_start="2026-01-01", period_end="2026-01-31"
    )
    assert claim["reference"] == "GA-2026-01"
    assert claim["donation_count"] == 2
    assert claim["donation_total_cents"] == 14_002
    assert claim["reclaim_total_cents"] == 3_501
    assert len(gift_aid.list_items(store, claim_id=claim["id"])) == 2
    with pytest.raises(RuleError):
        gift_aid.create_claim(
            store,
            ACTOR,
            reference="GA-2026-01B",
            period_start="2026-01-01",
            period_end="2026-01-31",
        )


def test_submit_and_payment_lifecycle(clinic):
    store = clinic["store"]
    _donor_with_gifts(store)
    claim = gift_aid.create_claim(
        store, ACTOR, reference="GA-1", period_start="2026-01-01", period_end="2026-01-31"
    )
    with pytest.raises(ValidationError):
        gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-01-15")
    with pytest.raises(StateError):
        gift_aid.record_payment(store, ACTOR, claim["id"], paid_cents=100)
    gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-02-01")
    with pytest.raises(RuleError):
        gift_aid.record_payment(store, ACTOR, claim["id"], paid_cents=3_502, paid_on="2026-02-10")
    part = gift_aid.record_payment(
        store, ACTOR, claim["id"], paid_cents=1_501, paid_on="2026-02-10"
    )
    assert part["status"] == "part_paid"
    assert part["outstanding_cents"] == 2_000
    with pytest.raises(StateError):
        gift_aid.reject_claim(store, ACTOR, claim["id"], rejection_detail="Short")
    paid = gift_aid.record_payment(
        store, ACTOR, claim["id"], paid_cents=2_000, paid_on="2026-02-20"
    )
    assert paid["status"] == "paid"
    assert paid["outstanding_cents"] == 0


def test_cancel_and_reject_release_donations(clinic):
    store = clinic["store"]
    _donor_with_gifts(store)
    draft = gift_aid.create_claim(
        store, ACTOR, reference="GA-2", period_start="2026-01-01", period_end="2026-01-31"
    )
    gift_aid.cancel_claim(store, ACTOR, draft["id"], note="Wrong period")
    again = gift_aid.create_claim(
        store, ACTOR, reference="GA-3", period_start="2026-01-01", period_end="2026-01-31"
    )
    assert again["donation_count"] == 2
    gift_aid.submit_claim(store, ACTOR, again["id"], submitted_on="2026-02-01")
    rejected = gift_aid.reject_claim(
        store, ACTOR, again["id"], rejection_detail="Declaration missing"
    )
    assert rejected["status"] == "rejected"
    assert rejected["items"] == 0
    third = gift_aid.create_claim(
        store, ACTOR, reference="GA-4", period_start="2026-01-01", period_end="2026-01-31"
    )
    assert third["donation_count"] == 2


def test_report_unclaimed_and_outstanding(clinic, desk_on):
    store = clinic["store"]
    _donor_with_gifts(store)
    desk_on("2026-01-31")
    claim = gift_aid.create_claim(
        store, ACTOR, reference="GA-5", period_start="2026-01-01", period_end="2026-01-31"
    )
    desk_on("2026-04-30")
    gift_aid.submit_claim(store, ACTOR, claim["id"], submitted_on="2026-02-01")
    report = gift_aid.gift_aid_report(store, as_of="2026-03-15")
    assert report["unclaimed"]["donations"] == 1
    assert report["unclaimed"]["reclaim_available_cents"] == 2_000
    assert report["totals"]["reclaim_outstanding_cents"] == 3_501
    assert report["awaiting_payment"][0]["days_since_submitted"] == 42
    assert "Declaration" not in str(report)


def test_empty_period_and_bad_dates_refused(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError):
        gift_aid.create_claim(
            store, ACTOR, reference="GA-6", period_start="2026-01-01", period_end="2026-01-31"
        )
    with pytest.raises(ValidationError):
        gift_aid.create_claim(
            store, ACTOR, reference="GA-7", period_start="2026-02-01", period_end="2026-01-01"
        )
