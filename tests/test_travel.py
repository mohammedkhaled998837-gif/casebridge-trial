"""Travel claims: mileage arithmetic, segregation, aging, summary."""

import pytest

from casebridge import travel
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def claim(clinic, reference="TRV-1", **kw):
    defaults = dict(
        staff_id=clinic["attorney"]["id"],
        purpose="Court duty solicitor cover",
        destination="County court",
        travelled_on="2026-12-01",
        mode="car",
        distance_km=40,
        rate_cents_per_km=45,
        other_costs_cents=600,
    )
    defaults.update(kw)
    return travel.add_claim(clinic["store"], ACTOR, reference=reference, **defaults)


def test_total_is_distance_times_rate_plus_other(clinic):
    made = claim(clinic)
    assert made["mileage_cents"] == 1800
    assert made["total_cents"] == 2400
    assert made["status"] == "draft"


def test_mode_guards(clinic):
    with pytest.raises(ValidationError, match="must record a distance"):
        claim(clinic, reference="TRV-2", distance_km=0)
    with pytest.raises(ValidationError, match="rate applied"):
        claim(clinic, reference="TRV-3", rate_cents_per_km=0, other_costs_cents=0)
    with pytest.raises(ValidationError, match="more than zero"):
        claim(
            clinic,
            reference="TRV-4",
            mode="public_transport",
            distance_km=0,
            rate_cents_per_km=0,
            other_costs_cents=0,
        )
    fare = claim(
        clinic,
        reference="TRV-5",
        mode="public_transport",
        distance_km=0,
        rate_cents_per_km=0,
        other_costs_cents=850,
    )
    assert fare["total_cents"] == 850


def test_duplicate_guard(clinic):
    claim(clinic)
    with pytest.raises(RuleError, match="already exists"):
        claim(clinic, purpose="Something else")
    with pytest.raises(RuleError, match="possible duplicate"):
        claim(clinic, reference="TRV-9")
    # A withdrawn claim no longer blocks a corrected re-claim.
    first = travel.list_claims(clinic["store"])[0]
    travel.withdraw_claim(clinic["store"], ACTOR, first["id"], reason="wrong rate")
    assert claim(clinic, reference="TRV-10")["status"] == "draft"


def test_approval_segregation_and_payment(clinic):
    store = clinic["store"]
    made = claim(clinic)
    with pytest.raises(StateError, match="only submitted"):
        travel.decide_claim(
            store,
            ACTOR,
            made["id"],
            decision="approved",
            approver_staff_id=clinic["supervisor"]["id"],
        )
    travel.submit_claim(store, ACTOR, made["id"], on="2026-12-02")
    with pytest.raises(RuleError, match="own travel claim"):
        travel.decide_claim(
            store,
            ACTOR,
            made["id"],
            decision="approved",
            approver_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(ValidationError, match="requires a note"):
        travel.decide_claim(
            store,
            ACTOR,
            made["id"],
            decision="rejected",
            approver_staff_id=clinic["supervisor"]["id"],
        )
    approved = travel.decide_claim(
        store,
        ACTOR,
        made["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-12-05",
    )
    assert approved["approver_name"] == "Sue Park"
    paid = travel.pay_claim(store, ACTOR, made["id"], on="2026-12-20")
    assert paid["status"] == "paid" and paid["paid_on"] == "2026-12-20"


def test_report_aging_and_summary(clinic):
    store = clinic["store"]
    slow = claim(clinic, reference="TRV-20", travelled_on="2026-11-02", purpose="Outreach")
    travel.submit_claim(store, ACTOR, slow["id"], on="2026-11-03")
    unpaid = claim(clinic, reference="TRV-21", travelled_on="2026-10-05", purpose="Training")
    travel.submit_claim(store, ACTOR, unpaid["id"], on="2026-10-06")
    travel.decide_claim(
        store,
        ACTOR,
        unpaid["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-10-10",
    )
    report = travel.travel_report(
        store, as_of="2026-12-25", decision_target_days=14, payment_target_days=30
    )
    assert report["totals"]["decision_overdue"] == 1
    assert report["totals"]["payment_overdue"] == 1
    assert report["totals"]["awaiting_payment_cents"] == 2400
    summary = travel.travel_summary(store)
    assert summary["totals"] == {"claims": 1, "distance_km": 40, "total_cents": 2400}
    assert summary["by_month"][0]["month"] == "2026-10"
    assert summary["by_staff"][0]["staff_name"] == "Ana Ruiz"
    stale = travel.stale_drafts(store, as_of="2026-12-25", days=30)
    assert stale["totals"]["claims"] == 0
    draft = claim(clinic, reference="TRV-22", travelled_on="2026-09-01", purpose="Old draft")
    stale = travel.stale_drafts(store, as_of="2026-12-25", days=30)
    assert [c["id"] for c in stale["claims"]] == [draft["id"]]


def test_travel_overdue_targets_are_clinic_choices_never_invented(clinic):
    store = clinic["store"]
    slow = claim(clinic, reference="TRV-30", travelled_on="2026-11-02", purpose="Outreach")
    travel.submit_claim(store, ACTOR, slow["id"], on="2026-11-03")
    unpaid = claim(clinic, reference="TRV-31", travelled_on="2026-10-05", purpose="Training")
    travel.submit_claim(store, ACTOR, unpaid["id"], on="2026-10-06")
    travel.decide_claim(
        store,
        ACTOR,
        unpaid["id"],
        decision="approved",
        approver_staff_id=clinic["supervisor"]["id"],
        on="2026-10-10",
    )
    # Ages are facts; overdue is a judgment only the clinic's targets make.
    listed = {c["reference"]: c for c in travel.list_claims(store, as_of="2026-12-25")}
    assert listed["TRV-30"]["awaiting_decision_days"] == 52
    assert listed["TRV-30"]["decision_overdue"] is None
    assert listed["TRV-31"]["awaiting_payment_days"] == 76
    assert listed["TRV-31"]["payment_overdue"] is None
    with pytest.raises(TypeError):
        travel.travel_report(store, as_of="2026-12-25")  # type: ignore[call-arg]
    with pytest.raises(ValidationError, match="decision_target_days"):
        travel.travel_report(
            store, as_of="2026-12-25", decision_target_days=0, payment_target_days=20
        )
    report = travel.travel_report(
        store, as_of="2026-12-25", decision_target_days=10, payment_target_days=20
    )
    assert report["decision_target_days"] == 10
    assert report["payment_target_days"] == 20
    assert report["totals"]["decision_overdue"] == 1
    assert report["totals"]["payment_overdue"] == 1
    # Same ages under wider clinic targets: nothing overdue.
    wide = travel.travel_report(
        store, as_of="2026-12-25", decision_target_days=60, payment_target_days=90
    )
    assert wide["totals"]["decision_overdue"] == 0
    assert wide["totals"]["payment_overdue"] == 0
