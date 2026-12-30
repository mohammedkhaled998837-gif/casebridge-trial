"""education pathways edges: attention items, cascades, refusal/expiry paths."""

import pytest
from conftest import CHOICES

from casebridge import accreditation, attention, education, journey, outreach, partners, pathways
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR
from tests.test_accreditation import assess_all, make_cycle
from tests.test_education import active_module, make_session
from tests.test_journey import make_map
from tests.test_pathways import active_pathway, make_partner, make_pathway


def test_attention_education_pathways_items(clinic):
    store = clinic["store"]
    module = active_module(store, review_due_on="2026-01-10")
    session = make_session(
        clinic,
        title="Past session",
        starts_at="2026-01-20T10:00:00+00:00",
        ends_at="2026-01-20T12:00:00+00:00",
    )
    partner, pathway = active_pathway(clinic)
    journey_map = make_map(clinic)
    journey.transition_map(store, ACTOR, journey_map["id"], to_status="active", on="2026-01-01")
    journey.create_pain_point(
        store,
        ACTOR,
        map_id=journey_map["id"],
        title="Overdue pain",
        severity="critical",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-02-01",
    )
    cycle = make_cycle(clinic)
    accreditation.create_action(
        store, ACTOR, cycle_id=cycle["id"], title="Overdue action", due_on="2026-02-01"
    )
    report = attention.attention_report(store, as_of="2027-01-01", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"education", "pathways", "journey", "accreditation"} <= areas
    messages = " ".join(item["message"] for item in report["items"])
    assert "review overdue" in messages
    assert "mandatory" in messages
    assert module["id"] and session["id"] and partner["id"] and pathway["id"]


def test_session_cancel_cascades_registrations(clinic):
    store = clinic["store"]
    session = make_session(clinic, capacity=1)
    education.register(store, ACTOR, session_id=session["id"], display_name="One")
    education.register(store, ACTOR, session_id=session["id"], display_name="Two")
    education.transition_session(
        store, ACTOR, session["id"], to_status="cancelled", cancel_reason="storm"
    )
    regs = education.list_registrations(store, session_id=session["id"])
    assert all(r["status"] == "cancelled" for r in regs)


def test_session_with_location_and_partner(clinic):
    store = clinic["store"]
    location = outreach.add_location(store, ACTOR, name="Community Hall", capacity=40)
    partner = make_partner(store)
    session = make_session(clinic, location_id=location["id"], partner_id=partner["id"])
    assert session["location_id"] == location["id"]
    partners.deactivate_partner(store, ACTOR, partner["id"])
    with pytest.raises(RuleError, match="partner is not active"):
        make_session(
            clinic,
            title="Later",
            partner_id=partner["id"],
            starts_at="2026-04-01T10:00:00+00:00",
            ends_at="2026-04-01T12:00:00+00:00",
        )


def test_pathway_expected_days_exceed_target(clinic):
    store = clinic["store"]
    partner = make_partner(store)
    pathway = make_pathway(clinic, partner=partner, target_days=10)
    readiness = pathways.pathway_readiness(store, pathway["id"])
    assert any("exceed target" in b for b in readiness["blockers"])


def test_journey_retired_map_rejects_stages(clinic):
    store = clinic["store"]
    journey_map = make_map(clinic)
    journey.transition_map(store, ACTOR, journey_map["id"], to_status="retired")
    with pytest.raises(StateError):
        journey.add_stage(store, ACTOR, map_id=journey_map["id"], name="extra")
    with pytest.raises(StateError):
        journey.transition_map(store, ACTOR, journey_map["id"], to_status="active")


def test_accreditation_refusal_requires_note(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    assess_all(clinic, cycle)
    for status in ("self_assessment", "evidence_review", "submitted"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status=status)
    with pytest.raises(RuleError, match="decision note"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status="refused")
    refused = accreditation.transition_cycle(
        store,
        ACTOR,
        cycle["id"],
        to_status="refused",
        decision_note="Evidence insufficient at visit",
    )
    assert refused["status"] == "refused"
    with pytest.raises(StateError):
        accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-06-01")


def test_accreditation_expiry_transition(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    assess_all(clinic, cycle)
    for status in ("self_assessment", "evidence_review", "submitted"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status=status)
    visit = accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-05-01")
    accreditation.resolve_visit(store, ACTOR, visit["id"], to_status="completed", outcome="Met")
    accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="awarded", expires_on="2026-12-01"
    )
    expired = accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status="expired")
    assert expired["status"] == "expired"
