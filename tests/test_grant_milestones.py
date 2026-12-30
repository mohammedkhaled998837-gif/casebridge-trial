"""Grant milestones: dependencies, verification independence, progress."""

import pytest

from casebridge import funding, grant_milestones, programmes
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _grant(store, **kw):
    programme = programmes.add_programme(
        store, ACTOR, name="Housing programme", issue_area="housing"
    )
    kw.setdefault("funder", "City Trust")
    kw.setdefault("currency", "EGP")
    kw.setdefault("amount_cents", 5_000_000)
    kw.setdefault("ends_on", "2026-12-31")
    return funding.add_grant(store, ACTOR, programme_id=programme["id"], **kw)


def test_add_validation(clinic):
    store = clinic["store"]
    grant = _grant(store)
    with pytest.raises(ValidationError):
        grant_milestones.add_milestone(
            store, ACTOR, grant_id=grant["id"], title="Late", due_on="2027-06-01"
        )
    with pytest.raises(ValidationError):
        grant_milestones.add_milestone(store, ACTOR, grant_id=grant["id"], title="X", kind="party")
    with pytest.raises(ValidationError):
        grant_milestones.add_milestone(store, ACTOR, grant_id=grant["id"], title="X", weight=0)
    milestone = grant_milestones.add_milestone(
        store,
        ACTOR,
        grant_id=grant["id"],
        title="Q1 report",
        kind="report",
        due_on="2026-04-15",
        weight=3,
    )
    assert milestone["status"] == "pending"


def test_dependency_blocks_submission_until_verified(clinic):
    store = clinic["store"]
    grant = _grant(store)
    first = grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Baseline data", due_on="2026-03-01"
    )
    second = grant_milestones.add_milestone(
        store,
        ACTOR,
        grant_id=grant["id"],
        title="Outcome report",
        due_on="2026-06-01",
        depends_on_id=first["id"],
    )
    assert second["blocked_by"] == first["id"]
    with pytest.raises(RuleError):
        grant_milestones.submit_milestone(store, ACTOR, second["id"], evidence_ref="doc-2")
    grant_milestones.submit_milestone(
        store,
        ACTOR,
        first["id"],
        evidence_ref="doc-1",
        submitted_by_staff_id=clinic["attorney"]["id"],
        on="2026-02-20",
    )
    with pytest.raises(RuleError):  # submitter cannot verify own work
        grant_milestones.verify_milestone(
            store, ACTOR, first["id"], verified_by_staff_id=clinic["attorney"]["id"]
        )
    verified = grant_milestones.verify_milestone(
        store, ACTOR, first["id"], verified_by_staff_id=clinic["supervisor"]["id"], on="2026-02-25"
    )
    assert verified["status"] == "verified"
    submitted = grant_milestones.submit_milestone(
        store, ACTOR, second["id"], evidence_ref="doc-2", on="2026-05-20"
    )
    assert submitted["blocked_by"] is None


def test_cross_grant_dependency_rejected(clinic):
    store = clinic["store"]
    grant = _grant(store)
    other_programme = programmes.add_programme(
        store, ACTOR, name="Family programme", issue_area="family"
    )
    other = funding.add_grant(
        store,
        ACTOR,
        programme_id=other_programme["id"],
        funder="County Fund",
        amount_cents=100_000,
        currency="EGP",
    )
    milestone = grant_milestones.add_milestone(store, ACTOR, grant_id=grant["id"], title="A")
    with pytest.raises(RuleError):
        grant_milestones.add_milestone(
            store, ACTOR, grant_id=other["id"], title="B", depends_on_id=milestone["id"]
        )


def test_waive_missed_and_weighted_progress(clinic):
    store = clinic["store"]
    grant = _grant(store)
    big = grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Big", weight=3, due_on="2026-03-01"
    )
    small = grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Small", weight=1, due_on="2026-03-01"
    )
    with pytest.raises(RuleError):  # not yet past due
        grant_milestones.mark_missed(store, ACTOR, small["id"], as_of="2026-02-01")
    missed = grant_milestones.mark_missed(store, ACTOR, small["id"], as_of="2026-03-05")
    assert missed["status"] == "missed"
    grant_milestones.start_milestone(store, ACTOR, small["id"])  # missed can restart
    with pytest.raises(ValidationError):
        grant_milestones.waive_milestone(store, ACTOR, small["id"], reason=" ")
    grant_milestones.waive_milestone(store, ACTOR, small["id"], reason="Funder agreed in writing")
    grant_milestones.submit_milestone(
        store,
        ACTOR,
        big["id"],
        evidence_ref="pack",
        submitted_by_staff_id=clinic["attorney"]["id"],
        on="2026-03-05",
    )
    progress = grant_milestones.grant_progress(store, grant["id"], as_of="2026-03-10")
    assert progress["completion_pct"] == 25.0  # waived 1 of 4 weight
    assert len(progress["awaiting_verification"]) == 1
    grant_milestones.verify_milestone(
        store, ACTOR, big["id"], verified_by_staff_id=clinic["supervisor"]["id"], on="2026-03-08"
    )
    progress = grant_milestones.grant_progress(store, grant["id"], as_of="2026-03-10")
    assert progress["completion_pct"] == 100.0
    with pytest.raises(StateError):
        grant_milestones.waive_milestone(store, ACTOR, big["id"], reason="too late")


def test_report_overdue_upcoming(clinic):
    store = clinic["store"]
    grant = _grant(store)
    grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Overdue", due_on="2026-01-15"
    )
    grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Soon", due_on="2026-02-20"
    )
    report = grant_milestones.milestones_report(store, as_of="2026-02-01")
    assert report["totals"]["overdue"] == 1
    assert report["totals"]["due_within_30d"] == 1
    assert report["grants"][0]["completion_pct"] == 0.0
    assert len(grant_milestones.list_milestones(store, status="pending")) == 2
