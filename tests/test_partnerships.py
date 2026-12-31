import pytest

from casebridge import partners, partnerships
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


@pytest.fixture()
def partner(clinic):
    return partners.add_partner(
        clinic["store"],
        ACTOR,
        organisation="Housing Advice Alliance",
        issue_areas="housing",
        response_target_days=7,
    )


def test_mou_lifecycle_needs_protocol_to_activate(clinic, partner):
    store = clinic["store"]
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="Joint housing clinic",
        starts_on="2026-02-01",
        ends_on="2027-01-31",
        review_on="2026-08-01",
    )
    with pytest.raises(StateError):
        partnerships.transition_mou(store, ACTOR, mou["id"], "active")
    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on="2026-01-20")
    with pytest.raises(RuleError):
        partnerships.transition_mou(store, ACTOR, mou["id"], "active")
    protocol = partnerships.add_protocol(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Referral pathway",
        area="referral",
        steps="Screen, consent, send, acknowledge",
        response_days=3,
    )
    assert protocol["version"] == 1
    active = partnerships.transition_mou(store, ACTOR, mou["id"], "active")
    assert active["signed_on"] == "2026-01-20"


def test_one_active_mou_per_partner_and_protocol_versioning(clinic, partner):
    store = clinic["store"]
    first = partnerships.create_mou(
        store, ACTOR, partner_id=partner["id"], title="First", starts_on="2026-01-01"
    )
    partnerships.add_protocol(store, ACTOR, mou_id=first["id"], title="Referrals v1")
    v2 = partnerships.add_protocol(
        store, ACTOR, mou_id=first["id"], title="Referrals v2", response_days=2
    )
    assert v2["version"] == 2
    active = partnerships.list_protocols(store, mou_id=first["id"])
    assert [p["version"] for p in active] == [2]
    assert len(partnerships.list_protocols(store, mou_id=first["id"], include_inactive=True)) == 2
    partnerships.transition_mou(store, ACTOR, first["id"], "signed")
    partnerships.transition_mou(store, ACTOR, first["id"], "active")
    second = partnerships.create_mou(
        store, ACTOR, partner_id=partner["id"], title="Second", starts_on="2026-06-01"
    )
    partnerships.add_protocol(store, ACTOR, mou_id=second["id"], title="Referrals")
    partnerships.transition_mou(store, ACTOR, second["id"], "signed")
    with pytest.raises(RuleError):
        partnerships.transition_mou(store, ACTOR, second["id"], "active")


def test_commitments_and_report(clinic, partner):
    store = clinic["store"]
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="MOU",
        starts_on="2026-01-01",
        ends_on="2026-04-01",
        review_on="2026-02-01",
    )
    partnerships.add_protocol(store, ACTOR, mou_id=mou["id"], title="Escalation", area="escalation")
    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on="2026-01-15")
    partnerships.transition_mou(store, ACTOR, mou["id"], "active", on="2026-01-16")
    commitment = partnerships.add_commitment(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Monthly joint review",
        side="joint",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-02-15",
    )
    with pytest.raises(RuleError):
        partnerships.complete_commitment(store, ACTOR, commitment["id"])
    report = partnerships.partnership_report(store, as_of="2026-03-01")
    row = report["mous"][0]
    assert row["overdue_commitments"] == 1
    assert row["expiring_soon"] is True
    assert row["review_overdue"] is True
    assert report["totals"]["active"] == 1
    done = partnerships.complete_commitment(
        store, ACTOR, commitment["id"], evidence_note="Minutes filed 2026-02-20", on="2026-02-20"
    )
    assert done["status"] == "done"
    assert (
        partnerships.partnership_report(store, as_of="2026-03-01")["totals"]["overdue_commitments"]
        == 0
    )


def test_protocol_review_overdue_reported(clinic, partner):
    store = clinic["store"]
    mou = partnerships.create_mou(
        store, ACTOR, partner_id=partner["id"], title="MOU", starts_on="2026-01-01"
    )
    partnerships.add_protocol(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Data sharing",
        area="data_sharing",
        review_on="2026-02-01",
    )
    report = partnerships.partnership_report(store, as_of="2026-03-01")
    assert report["totals"]["protocols_review_overdue"] == 1
    assert len(report["mous"][0]["protocols_review_overdue"]) == 1
