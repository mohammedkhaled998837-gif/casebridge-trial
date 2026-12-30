"""Referral pathways: readiness gates, uses, deviations, gaps."""

import pytest

from casebridge import intakes, partners, pathways, scheduling
from casebridge.errors import ConflictError, RuleError, StateError
from tests.conftest import ACTOR, make_person


def make_partner(store, name="Housing Advice Co"):
    return partners.add_partner(
        store, ACTOR, organisation=name, issue_areas="housing", response_target_days=7
    )


def make_pathway(clinic, partner=None, **kwargs):
    store = clinic["store"]
    defaults = {
        "name": "Housing referral route",
        "issue_area": "housing",
        "owner_staff_id": clinic["supervisor"]["id"],
        "target_days": 30,
        "review_on": "2026-12-01",
    }
    defaults.update(kwargs)
    pathway = pathways.create_pathway(store, ACTOR, **defaults)
    if partner is not None:
        pathways.add_step(
            store,
            ACTOR,
            pathway_id=pathway["id"],
            title="Triage",
            step_kind="triage",
            expected_days=2,
        )
        pathways.add_step(
            store,
            ACTOR,
            pathway_id=pathway["id"],
            title="Refer to partner",
            step_kind="refer",
            partner_id=partner["id"],
            expected_days=5,
            handoff_method="secure email",
            required_documents="tenancy agreement",
        )
        pathways.add_step(
            store,
            ACTOR,
            pathway_id=pathway["id"],
            title="Check outcome",
            step_kind="follow_up",
            expected_days=14,
        )
    return pathway


def active_pathway(clinic):
    partner = make_partner(clinic["store"])
    pathway = make_pathway(clinic, partner=partner)
    pathways.transition_pathway(
        clinic["store"], ACTOR, pathway["id"], to_status="active", on="2026-01-01"
    )
    return partner, pathway


def make_intake(clinic, issue="housing"):
    store = clinic["store"]
    person = make_person(store)
    return intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area=issue,
        summary="Help",
        received_on="2026-01-05",
    )


def test_pathway_readiness_blockers(clinic):
    store = clinic["store"]
    pathway = make_pathway(clinic)
    readiness = pathways.pathway_readiness(store, pathway["id"])
    assert not readiness["ready"]
    assert any("two steps" in b for b in readiness["blockers"])
    assert any("no refer" in b for b in readiness["blockers"])
    assert any("follow_up" in b for b in readiness["blockers"])
    with pytest.raises(RuleError, match="not ready"):
        pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="active")
    with pytest.raises(ConflictError):
        make_pathway(clinic)


def test_step_rules(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    pathway = make_pathway(clinic)
    with pytest.raises(RuleError, match="requires a partner"):
        pathways.add_step(store, ACTOR, pathway_id=pathway["id"], title="Refer", step_kind="refer")
    step = pathways.add_step(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        title="Refer",
        step_kind="refer",
        partner_id=partner["id"],
        position=2,
    )
    with pytest.raises(ConflictError, match="position"):
        pathways.add_step(
            store, ACTOR, pathway_id=pathway["id"], title="Again", step_kind="triage", position=2
        )
    readiness = pathways.pathway_readiness(store, pathway["id"])
    assert any("without gaps" in b for b in readiness["blockers"])
    assert any("handoff" in b for b in readiness["blockers"])
    removed = pathways.remove_step(store, ACTOR, step["id"])
    assert removed["removed_step_id"] == step["id"]


def test_activation_and_review(clinic):
    store = clinic["store"]
    partner, pathway = active_pathway(clinic)
    listed = pathways.list_pathways(store, status="active", issue_area="housing")
    assert listed[0]["step_count"] == 3
    with pytest.raises(StateError, match="pause"):
        pathways.remove_step(store, ACTOR, 1)
    reviewed = pathways.review_pathway(
        store, ACTOR, pathway["id"], review_on="2027-06-01", on="2026-06-01"
    )
    assert reviewed["last_reviewed_on"] == "2026-06-01"
    pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="paused")
    pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="active", on="2026-06-02")
    assert partner["active"]


def test_inactive_partner_blocks_activation(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    pathway = make_pathway(clinic, partner=partner)
    partners.deactivate_partner(store, ACTOR, partner["id"])
    readiness = pathways.pathway_readiness(store, pathway["id"])
    assert any("inactive" in b for b in readiness["blockers"])


def test_pathway_use_lifecycle(clinic):
    store = clinic["store"]
    partner, pathway = active_pathway(clinic)
    intake = make_intake(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="Housing help",
        sent_on="2026-01-06",
        intake_id=intake["id"],
        partner_id=partner["id"],
    )
    use = pathways.start_use(
        store, ACTOR, pathway_id=pathway["id"], referral_id=referral["id"], started_on="2026-01-06"
    )
    assert use["intake_id"] == intake["id"]
    with pytest.raises(ConflictError, match="already tracked"):
        pathways.start_use(store, ACTOR, pathway_id=pathway["id"], referral_id=referral["id"])
    with pytest.raises(RuleError, match="deviation"):
        pathways.advance_use(store, ACTOR, use["id"], to_position=3)
    pathways.advance_use(store, ACTOR, use["id"], to_position=2)
    with pytest.raises(RuleError, match="outcome"):
        pathways.advance_use(store, ACTOR, use["id"], to_position=3, to_status="completed")
    done = pathways.advance_use(
        store,
        ACTOR,
        use["id"],
        to_position=3,
        to_status="completed",
        on="2026-01-20",
        outcome="partner accepted",
    )
    assert done["status"] == "completed"
    with pytest.raises(StateError):
        pathways.advance_use(store, ACTOR, use["id"], to_position=3)
    assert pathways.list_uses(store, pathway_id=pathway["id"], status="completed")


def test_pathway_use_guards(clinic):
    store = clinic["store"]
    partner, pathway = active_pathway(clinic)
    other = make_partner(store, name="Other Org")
    intake = make_intake(clinic, issue="benefits")
    with pytest.raises(RuleError, match="does not match"):
        pathways.start_use(store, ACTOR, pathway_id=pathway["id"], intake_id=intake["id"])
    housing_intake = make_intake(clinic)
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="Help",
        sent_on="2026-01-06",
        intake_id=housing_intake["id"],
        partner_id=other["id"],
    )
    with pytest.raises(RuleError, match="not on this pathway"):
        pathways.start_use(store, ACTOR, pathway_id=pathway["id"], referral_id=referral["id"])
    with pytest.raises(RuleError, match="referral_id or"):
        pathways.start_use(store, ACTOR, pathway_id=pathway["id"])
    use = pathways.start_use(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        intake_id=housing_intake["id"],
        started_on="2026-01-06",
    )
    with pytest.raises(RuleError, match="retire"):
        pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="retired")
    abandoned = pathways.advance_use(
        store, ACTOR, use["id"], to_status="abandoned", deviation_reason="client moved away"
    )
    assert abandoned["status"] == "abandoned"
    pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="retired")
    with pytest.raises(StateError):
        pathways.start_use(store, ACTOR, pathway_id=pathway["id"], intake_id=housing_intake["id"])


def test_pathway_report(clinic):
    store = clinic["store"]
    partner, pathway = active_pathway(clinic)
    make_partner(store, name="Unused Org")
    intake = make_intake(clinic)
    use = pathways.start_use(
        store, ACTOR, pathway_id=pathway["id"], intake_id=intake["id"], started_on="2026-01-01"
    )
    pathways.advance_use(
        store,
        ACTOR,
        use["id"],
        to_position=3,
        to_status="completed",
        on="2026-01-11",
        outcome="done",
        deviation_reason="urgent, skipped triage queue",
    )
    stale_intake = make_intake(clinic)
    pathways.start_use(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        intake_id=stale_intake["id"],
        started_on="2026-01-01",
    )
    report = pathways.pathway_report(store, as_of="2027-01-01")
    assert report["totals"]["active"] == 1
    assert report["mean_completion_days"] == 10.0
    assert "benefits" in report["uncovered_issue_areas"]
    assert "housing" not in report["uncovered_issue_areas"]
    assert report["review_overdue"][0]["id"] == pathway["id"]
    assert report["partners_not_on_any_pathway"][0]["organisation"] == "Unused Org"
    assert len(report["stale_in_progress"]) == 1
    row = report["by_pathway"][0]
    assert row["within_target_pct"] == 100.0
    assert row["deviations"] == 1


def test_clone_pathway_copies_steps_as_draft(clinic):
    store = clinic["store"]
    _partner, pathway = active_pathway(clinic)
    cloned = pathways.clone_pathway(store, ACTOR, pathway["id"], name="Housing route v2")
    assert cloned["status"] == "draft"
    readiness = pathways.pathway_readiness(store, cloned["id"])
    assert len(readiness["steps"]) == 3
    assert readiness["ready"]
    with pytest.raises(ConflictError):
        pathways.clone_pathway(store, ACTOR, pathway["id"], name="Housing route v2")
