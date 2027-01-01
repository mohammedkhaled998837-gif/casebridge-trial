"""Insurance: activation overlap, renewal supersede, claims, gaps."""

import pytest

from casebridge import insurance
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _policy(clinic, **kw):
    kw.setdefault("insurer", "Harbor Mutual")
    kw.setdefault("policy_ref", "PI-2026")
    kw.setdefault("cover_type", "professional_indemnity")
    kw.setdefault("starts_on", "2026-01-01")
    kw.setdefault("ends_on", "2026-12-31")
    kw.setdefault("premium_cents", 240_000)
    kw.setdefault("excess_cents", 50_000)
    kw.setdefault("coverage_cents", 100_000_000)
    kw.setdefault("owner_staff_id", clinic["supervisor"]["id"])
    return insurance.add_policy(clinic["store"], ACTOR, **kw)


def _active(clinic, **kw):
    policy = _policy(clinic, **kw)
    return insurance.transition_policy(
        clinic["store"], ACTOR, policy["id"], to_status="active", on="2026-01-01"
    )


def test_activation_overlap_refused(clinic):
    _active(clinic)
    rival = _policy(clinic, policy_ref="PI-ALT", insurer="Other Co")
    with pytest.raises(RuleError):
        insurance.transition_policy(
            clinic["store"], ACTOR, rival["id"], to_status="active", on="2026-02-01"
        )
    with pytest.raises(RuleError):
        _policy(clinic)  # duplicate reference
    with pytest.raises(ValidationError):
        _policy(clinic, policy_ref="X-1", ends_on="2026-01-01")
    liability = _active(
        clinic, policy_ref="PL-2026", cover_type="public_liability", premium_cents=90_000
    )
    assert liability["status"] == "active"


def test_renewal_supersedes_on_activation(clinic):
    store = clinic["store"]
    current = _policy(clinic, policy_ref="PI-2025", starts_on="2025-01-01", ends_on="2025-12-31")
    current = insurance.transition_policy(
        store, ACTOR, current["id"], to_status="active", on="2025-01-01"
    )
    renewal = insurance.renew_policy(
        store,
        ACTOR,
        current["id"],
        policy_ref="PI-2026",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        premium_cents=255_000,
    )
    assert renewal["status"] == "draft"
    assert renewal["supersedes_id"] == current["id"]
    assert renewal["excess_cents"] == current["excess_cents"]
    assert renewal["insurer"] == current["insurer"]
    listed = insurance.list_policies(store, status="active", as_of="2025-12-15")
    assert listed[0]["renewal_due"] and listed[0]["days_to_expiry"] == 16
    activated = insurance.transition_policy(
        store, ACTOR, renewal["id"], to_status="active", on="2026-01-01"
    )
    assert activated["status"] == "active"
    old = insurance.list_policies(store, as_of="2026-01-02")
    statuses = {p["policy_ref"]: p["status"] for p in old}
    # Non-overlapping renewal leaves the old policy active until it lapses.
    assert statuses["PI-2025"] == "active"
    lapsed = insurance.transition_policy(
        store, ACTOR, current["id"], to_status="lapsed", on="2026-01-02"
    )
    assert lapsed["status"] == "lapsed"
    with pytest.raises(StateError):
        insurance.transition_policy(
            store, ACTOR, current["id"], to_status="active", on="2026-01-03"
        )


def test_overlapping_renewal_supersedes(clinic):
    current = _active(clinic)
    store = clinic["store"]
    renewal = insurance.renew_policy(
        store,
        ACTOR,
        current["id"],
        policy_ref="PI-2026B",
        starts_on="2026-07-01",
        ends_on="2027-06-30",
    )
    insurance.transition_policy(store, ACTOR, renewal["id"], to_status="active", on="2026-07-01")
    statuses = {p["policy_ref"]: p["status"] for p in insurance.list_policies(store)}
    assert statuses == {"PI-2026": "superseded", "PI-2026B": "active"}


def test_claims_lifecycle_and_limits(clinic):
    policy = _active(clinic)
    store = clinic["store"]
    with pytest.raises(RuleError):  # incident outside policy period
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-0",
            title="Old incident",
            incident_on="2025-06-01",
            amount_claimed_cents=10_000,
        )
    claim = insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="cl-1",
        title="Missed filing allegation",
        incident_on="2026-03-01",
        reported_on="2026-03-05",
        amount_claimed_cents=40_000,
        handler_staff_id=clinic["supervisor"]["id"],
    )
    assert claim["claim_ref"] == "CL-1" and claim["below_excess"]
    with pytest.raises(RuleError):
        insurance.add_claim(
            store,
            ACTOR,
            policy_id=policy["id"],
            claim_ref="CL-1",
            title="Duplicate",
            incident_on="2026-03-02",
            amount_claimed_cents=1_000,
        )
    with pytest.raises(ValidationError):
        insurance.transition_claim(store, ACTOR, claim["id"], to_status="approved", on="2026-03-20")
    approved = insurance.transition_claim(
        store,
        ACTOR,
        claim["id"],
        to_status="approved",
        on="2026-03-20",
        decision_note="Insurer accepted notification",
    )
    assert approved["status"] == "approved"
    with pytest.raises(RuleError):  # open claim blocks cancellation
        insurance.transition_policy(
            store,
            ACTOR,
            policy["id"],
            to_status="cancelled",
            on="2026-03-21",
            note="Switching insurer",
        )
    with pytest.raises(RuleError):  # above coverage limit
        insurance.transition_claim(
            store,
            ACTOR,
            claim["id"],
            to_status="settled",
            on="2026-04-01",
            amount_settled_cents=200_000_000,
        )
    settled = insurance.transition_claim(
        store, ACTOR, claim["id"], to_status="settled", on="2026-04-01", amount_settled_cents=35_000
    )
    assert settled["status"] == "settled" and settled["settled_on"] == "2026-04-01"
    with pytest.raises(StateError):
        insurance.transition_claim(
            store, ACTOR, claim["id"], to_status="withdrawn", on="2026-04-02"
        )


def test_report_gaps_and_stale_claims(clinic):
    policy = _active(clinic)
    store = clinic["store"]
    insurance.add_claim(
        store,
        ACTOR,
        policy_id=policy["id"],
        claim_ref="CL-9",
        title="Slow claim",
        incident_on="2026-01-10",
        reported_on="2026-01-12",
        amount_claimed_cents=500_000,
    )
    report = insurance.insurance_report(store, as_of="2026-03-01")
    assert report["coverage_gaps"] == ["public_liability", "employers_liability"]
    assert report["totals"]["active_premium_cents"] == 240_000
    assert report["totals"]["stale_claims"] == 1
    assert report["totals"]["below_excess_open_claims"] == 0
    expired = insurance.insurance_report(store, as_of="2027-02-01")
    assert expired["totals"]["expired_but_active"] == 1
    assert "professional_indemnity" in expired["coverage_gaps"]


def test_cover_counts_from_its_first_day(clinic):
    store = clinic["store"]
    current = _active(clinic)
    renewal = insurance.renew_policy(
        store,
        ACTOR,
        current["id"],
        policy_ref="PI-2027",
        starts_on="2027-01-01",
        ends_on="2027-12-31",
        premium_cents=260_000,
    )
    later = _policy(
        clinic,
        policy_ref="EL-2027",
        cover_type="employers_liability",
        starts_on="2027-02-01",
        ends_on="2028-01-31",
        premium_cents=50_000,
    )
    for policy in (renewal, later):
        insurance.transition_policy(store, ACTOR, policy["id"], to_status="active", on="2026-01-02")

    def found(day):
        report = insurance.insurance_report(store, as_of=day)
        return report["totals"]["active_premium_cents"], report["coverage_gaps"]

    both = ["public_liability", "employers_liability"]
    assert found("2026-12-10") == (240_000, both)
    assert found("2027-01-01") == (260_000, both)
    assert found("2027-02-01") == (310_000, ["public_liability"])


def test_a_policy_replaced_early_covers_until_the_renewal_starts(clinic):
    store = clinic["store"]
    current = _active(clinic)
    renewal = insurance.renew_policy(
        store,
        ACTOR,
        current["id"],
        policy_ref="PI-2026B",
        starts_on="2026-07-01",
        ends_on="2027-06-30",
        premium_cents=260_000,
    )
    insurance.transition_policy(store, ACTOR, renewal["id"], to_status="active", on="2026-01-02")
    for day, premium in (("2026-06-30", 240_000), ("2026-07-01", 260_000)):
        report = insurance.insurance_report(store, as_of=day)
        assert report["totals"]["active_premium_cents"] == premium
        assert "professional_indemnity" not in report["coverage_gaps"]
