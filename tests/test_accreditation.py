"""Accreditation readiness: criteria, evidence, verification, award."""

import pytest

from casebridge import accreditation
from casebridge.errors import ConflictError, RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def make_framework(store, seed=True, name="Clinic Quality Standard"):
    framework = accreditation.create_framework(
        store, ACTOR, name=name, body="Quality Board", version="2026"
    )
    if seed:
        accreditation.seed_default_criteria(store, ACTOR, framework["id"])
    accreditation.transition_framework(store, ACTOR, framework["id"], to_status="active")
    return framework


def make_cycle(clinic, framework=None):
    store = clinic["store"]
    framework = framework or make_framework(store)
    return accreditation.create_cycle(
        store,
        ACTOR,
        framework_id=framework["id"],
        title="2026 accreditation",
        lead_staff_id=clinic["supervisor"]["id"],
        target_on="2026-09-01",
    )


def assess_all(clinic, cycle, result="met"):
    store = clinic["store"]
    readiness = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    for assessment in readiness["assessments"]:
        accreditation.assess_criterion(
            store,
            ACTOR,
            assessment["id"],
            result=result,
            evidence_ref=f"evidence/{assessment['code']}.pdf",
            assessed_by_staff_id=clinic["attorney"]["id"],
            on="2026-03-01",
        )
        accreditation.verify_assessment(
            store,
            ACTOR,
            assessment["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on="2026-03-02",
        )


def test_framework_and_seed(clinic):
    store = clinic["store"]
    framework = accreditation.create_framework(store, ACTOR, name="Standard", version="1")
    with pytest.raises(RuleError, match="at least one criterion"):
        accreditation.transition_framework(store, ACTOR, framework["id"], to_status="active")
    seeded = accreditation.seed_default_criteria(store, ACTOR, framework["id"])
    assert seeded["created_count"] == 8
    again = accreditation.seed_default_criteria(store, ACTOR, framework["id"])
    assert again["created_count"] == 0
    assert len(again["skipped"]) == 8
    with pytest.raises(ConflictError):
        accreditation.add_criterion(
            store, ACTOR, framework_id=framework["id"], code="GOV-1", title="Duplicate"
        )
    accreditation.transition_framework(store, ACTOR, framework["id"], to_status="active")
    listed = accreditation.list_frameworks(store, status="active")
    assert listed[0]["criterion_count"] == 8


def test_cycle_creation_seeds_pending_assessments(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    readiness = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    assert readiness["criteria_total"] == 8
    assert readiness["criteria_pending"] == 8
    assert readiness["readiness_pct"] == 0.0
    assert readiness["mandatory_unmet"] == 5
    assert not readiness["ready_to_submit"]
    with pytest.raises(ConflictError, match="live accreditation cycle"):
        accreditation.create_cycle(
            store, ACTOR, framework_id=cycle["framework_id"], title="Second attempt"
        )


def test_assessment_evidence_and_verification_rules(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    assessment = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)[
        "assessments"
    ][0]
    with pytest.raises(RuleError, match="evidence"):
        accreditation.assess_criterion(store, ACTOR, assessment["id"], result="met")
    with pytest.raises(StateError, match="pending"):
        accreditation.verify_assessment(
            store, ACTOR, assessment["id"], verified_by_staff_id=clinic["supervisor"]["id"]
        )
    accreditation.assess_criterion(
        store,
        ACTOR,
        assessment["id"],
        result="met",
        evidence_ref="board-minutes.pdf",
        assessed_by_staff_id=clinic["attorney"]["id"],
    )
    with pytest.raises(RuleError, match="own assessment"):
        accreditation.verify_assessment(
            store, ACTOR, assessment["id"], verified_by_staff_id=clinic["attorney"]["id"]
        )
    verified = accreditation.verify_assessment(
        store, ACTOR, assessment["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    assert verified["verified_on"]
    # Re-assessing clears verification.
    reassessed = accreditation.assess_criterion(
        store,
        ACTOR,
        assessment["id"],
        result="partial",
        evidence_ref="board-minutes.pdf",
        assessed_by_staff_id=clinic["attorney"]["id"],
    )
    assert reassessed["verified_by_staff_id"] is None
    with pytest.raises(RuleError, match="rationale"):
        accreditation.assess_criterion(store, ACTOR, assessment["id"], result="not_applicable")


def test_readiness_weighting_and_blockers(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    assess_all(clinic, cycle)
    readiness = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    assert readiness["readiness_pct"] == 100.0
    assert readiness["ready_to_submit"]
    assert readiness["blockers"] == []


def test_cycle_submission_and_award(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    for status in ("self_assessment", "evidence_review"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status=status)
    with pytest.raises(RuleError, match="not ready to submit"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status="submitted")
    assess_all(clinic, cycle)
    accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="submitted", on="2026-04-01"
    )
    with pytest.raises(StateError, match="frozen"):
        assessment = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)[
            "assessments"
        ][0]
        accreditation.assess_criterion(
            store, ACTOR, assessment["id"], result="partial", evidence_ref="x.pdf"
        )
    with pytest.raises(RuleError, match="assessor visit"):
        accreditation.transition_cycle(
            store, ACTOR, cycle["id"], to_status="awarded", expires_on="2029-04-01"
        )
    visit = accreditation.schedule_visit(
        store, ACTOR, cycle_id=cycle["id"], visit_on="2026-04-10", assessor_name="External"
    )
    with pytest.raises(RuleError, match="outcome"):
        accreditation.resolve_visit(store, ACTOR, visit["id"], to_status="completed")
    accreditation.resolve_visit(
        store,
        ACTOR,
        visit["id"],
        to_status="completed",
        outcome="Standard met",
        report_ref="visit-report.pdf",
    )
    with pytest.raises(RuleError, match="expiry"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status="awarded")
    awarded = accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="awarded", on="2026-04-15", expires_on="2029-04-15"
    )
    assert awarded["status"] == "awarded"
    assert accreditation.list_cycles(store, status="awarded")


def test_conditional_and_refused(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    assess_all(clinic, cycle)
    for status in ("self_assessment", "evidence_review", "submitted"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status=status)
    visit = accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-05-01")
    accreditation.resolve_visit(
        store, ACTOR, visit["id"], to_status="completed", outcome="Conditions apply"
    )
    with pytest.raises(RuleError, match="conditional"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status="conditional")
    action = accreditation.create_action(
        store,
        ACTOR,
        cycle_id=cycle["id"],
        title="Publish language plan",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-06-01",
    )
    conditional = accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="conditional", on="2026-05-02"
    )
    assert conditional["status"] == "conditional"
    with pytest.raises(RuleError, match="evidence"):
        accreditation.transition_action(store, ACTOR, action["id"], to_status="done")
    accreditation.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="plan published"
    )
    awarded = accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="awarded", expires_on="2029-05-02"
    )
    assert awarded["status"] == "awarded"
    assert accreditation.list_actions(store, status="done")


def test_action_and_visit_guards(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    other_framework = make_framework(store, name="Second Standard")
    # Live-cycle rule is per framework; a second framework can run.
    other_cycle = accreditation.create_cycle(
        store, ACTOR, framework_id=other_framework["id"], title="Other"
    )
    assessment = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)[
        "assessments"
    ][0]
    with pytest.raises(RuleError, match="different cycle"):
        accreditation.create_action(
            store, ACTOR, cycle_id=other_cycle["id"], title="Wrong", assessment_id=assessment["id"]
        )
    visit = accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-05-01")
    with pytest.raises(ConflictError, match="already scheduled"):
        accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-05-01")
    accreditation.resolve_visit(store, ACTOR, visit["id"], to_status="cancelled")
    with pytest.raises(StateError):
        accreditation.resolve_visit(store, ACTOR, visit["id"], to_status="completed", outcome="x")


def test_accreditation_report(clinic):
    store = clinic["store"]
    cycle = make_cycle(clinic)
    accreditation.create_action(
        store, ACTOR, cycle_id=cycle["id"], title="Overdue fix", due_on="2026-01-01"
    )
    report = accreditation.accreditation_report(
        store, as_of="2026-06-01", partial_credit_percent=None
    )
    assert report["totals"]["cycles"] == 1
    assert report["totals"]["in_progress"] == 1
    assert report["overdue_actions"][0]["title"] == "Overdue fix"
    assert report["cycles"][0]["mandatory_unmet"] == 5
    assess_all(clinic, cycle)
    for status in ("self_assessment", "evidence_review", "submitted"):
        accreditation.transition_cycle(store, ACTOR, cycle["id"], to_status=status)
    visit = accreditation.schedule_visit(store, ACTOR, cycle_id=cycle["id"], visit_on="2026-06-02")
    accreditation.resolve_visit(store, ACTOR, visit["id"], to_status="completed", outcome="Met")
    accreditation.transition_cycle(
        store, ACTOR, cycle["id"], to_status="awarded", expires_on="2026-09-01"
    )
    report = accreditation.accreditation_report(
        store, as_of="2026-06-15", partial_credit_percent=None
    )
    assert report["expiring_within_180d"][0]["id"] == cycle["id"]
    report = accreditation.accreditation_report(
        store, as_of="2027-01-01", partial_credit_percent=None
    )
    assert report["expired_unmarked"][0]["id"] == cycle["id"]


def test_list_criteria_by_category(clinic):
    store = clinic["store"]
    framework = make_framework(store)
    all_criteria = accreditation.list_criteria(store, framework_id=framework["id"])
    assert len(all_criteria) == 8
    access = accreditation.list_criteria(store, framework_id=framework["id"], category="access")
    assert {c["code"] for c in access} == {"ACC-1", "EQ-1"}


def test_partial_credit_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    framework = accreditation.create_framework(
        store, ACTOR, name="Partial Credit Standard", body="Board", version="1"
    )
    for code, weight in (("A-1", 3), ("B-1", 1), ("C-1", 4)):
        accreditation.add_criterion(
            store, ACTOR, framework_id=framework["id"], code=code, title=code, weight=weight
        )
    accreditation.transition_framework(store, ACTOR, framework["id"], to_status="active")
    cycle = accreditation.create_cycle(
        store, ACTOR, framework_id=framework["id"], title="Partial credit cycle"
    )
    assessments = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)[
        "assessments"
    ]
    by_code = {a["code"]: a for a in assessments}
    accreditation.assess_criterion(
        store,
        ACTOR,
        by_code["A-1"]["id"],
        result="met",
        evidence_ref="a.pdf",
        assessed_by_staff_id=clinic["attorney"]["id"],
    )
    accreditation.assess_criterion(
        store,
        ACTOR,
        by_code["B-1"]["id"],
        result="partial",
        evidence_ref="b.pdf",
        assessed_by_staff_id=clinic["attorney"]["id"],
    )
    # Hand totals: weights met 3 + partial 1 + pending 4 = 8.
    ready = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=40)
    assert ready["readiness_pct"] == 42.5  # (3 + 0.4) / 8
    assert ready["partial_credit_percent"] == 40
    ready = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=0)
    assert ready["readiness_pct"] == 37.5  # 3 / 8, partial earns nothing
    ready = accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=None)
    assert ready["readiness_pct"] is None  # not assessed, never invented 0.5
    report = accreditation.accreditation_report(
        store, as_of="2026-06-01", partial_credit_percent=40
    )
    assert report["partial_credit_percent"] == 40
    assert report["cycles"][0]["readiness_pct"] == 42.5
    for bad in (-1, 101, True, "40"):
        with pytest.raises(ValidationError, match="partial_credit_percent"):
            accreditation.cycle_readiness(store, cycle["id"], partial_credit_percent=bad)
