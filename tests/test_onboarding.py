"""Onboarding: template tasks, waivers, probation reviews, completion."""

import pytest

from casebridge import intakes, onboarding
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _starter(clinic):
    store = clinic["store"]
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    buddy = intakes.add_staff(
        store, ACTOR, name="Ben Buddy", role="attorney", languages="en", capacity=20
    )
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-02-02",
        probation_ends_on="2026-05-02",
        buddy_staff_id=buddy["id"],
        manager_staff_id=clinic["supervisor"]["id"],
    )
    return starter, buddy, case


def _settle_mandatory(clinic, case):
    store = clinic["store"]
    for task in case["tasks"]:
        if task["mandatory"]:
            case = onboarding.complete_task(
                store,
                ACTOR,
                task["id"],
                completed_by_staff_id=clinic["supervisor"]["id"],
                on="2026-02-10",
                evidence_note="filed",
            )
    return case


def test_start_seeds_template_and_guards(clinic):
    store = clinic["store"]
    starter, buddy, case = _starter(clinic)
    assert len(case["tasks"]) == len(onboarding.TEMPLATE_TASKS)
    assert case["mandatory_total"] == 6 and case["mandatory_pending"] == 6
    assert case["tasks"][0]["code"] == "contract_signed"
    assert case["tasks"][0]["due_on"] == "2026-02-09"
    with pytest.raises(RuleError):  # second open case
        onboarding.start_onboarding(
            store,
            ACTOR,
            staff_id=starter["id"],
            start_on="2026-02-03",
            probation_ends_on="2026-05-03",
        )
    with pytest.raises(ValidationError):  # buddy is self
        onboarding.start_onboarding(
            store,
            ACTOR,
            staff_id=buddy["id"],
            start_on="2026-02-02",
            probation_ends_on="2026-05-02",
            buddy_staff_id=buddy["id"],
        )
    with pytest.raises(ValidationError):  # probation over a year
        onboarding.start_onboarding(
            store,
            ACTOR,
            staff_id=buddy["id"],
            start_on="2026-02-02",
            probation_ends_on="2027-06-02",
        )


def test_task_complete_waive_and_custom(clinic):
    store = clinic["store"]
    starter, buddy, case = _starter(clinic)
    task = case["tasks"][0]
    with pytest.raises(ValidationError):  # mandatory needs evidence
        onboarding.complete_task(
            store, ACTOR, task["id"], completed_by_staff_id=starter["id"], on="2026-02-03"
        )
    case = onboarding.complete_task(
        store,
        ACTOR,
        task["id"],
        completed_by_staff_id=starter["id"],
        on="2026-02-03",
        evidence_note="signed copy filed",
    )
    assert case["mandatory_settled"] == 1
    with pytest.raises(StateError):
        onboarding.complete_task(
            store,
            ACTOR,
            task["id"],
            completed_by_staff_id=starter["id"],
            on="2026-02-04",
            evidence_note="again",
        )
    second = case["tasks"][1]
    with pytest.raises(RuleError):  # buddy is not supervisor/coordinator
        onboarding.waive_task(
            store, ACTOR, second["id"], waived_by_staff_id=buddy["id"], reason="n/a"
        )
    case = onboarding.waive_task(
        store,
        ACTOR,
        second["id"],
        waived_by_staff_id=clinic["supervisor"]["id"],
        reason="paid via agency for first month",
    )
    assert case["mandatory_settled"] == 2
    case = onboarding.add_task(
        store,
        ACTOR,
        case_id=case["id"],
        code="court tour",
        title="Court building tour",
        due_on="2026-02-20",
        mandatory=False,
    )
    assert case["tasks"][-1]["code"] == "court_tour"
    with pytest.raises(RuleError):
        onboarding.add_task(
            store, ACTOR, case_id=case["id"], code="court_tour", title="dup", due_on="2026-02-21"
        )


def test_probation_reviews_and_extension(clinic):
    store = clinic["store"]
    starter, buddy, case = _starter(clinic)
    with pytest.raises(RuleError):  # buddy cannot review
        onboarding.schedule_review(
            store,
            ACTOR,
            case_id=case["id"],
            kind="day_30",
            due_on="2026-03-04",
            reviewer_staff_id=clinic["attorney"]["id"],
        )
    # attorney is not supervisor/coordinator; supervisor can review.
    case = onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="day_30",
        due_on="2026-03-04",
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    review = case["reviews"][0]
    with pytest.raises(ValidationError):  # passed only on final
        onboarding.complete_review(
            store, ACTOR, review["id"], outcome="passed", held_on="2026-03-04"
        )
    with pytest.raises(ValidationError):  # concerns needs summary
        onboarding.complete_review(
            store, ACTOR, review["id"], outcome="concerns", held_on="2026-03-04"
        )
    case = onboarding.complete_review(
        store,
        ACTOR,
        review["id"],
        outcome="on_track",
        held_on="2026-03-04",
        summary="settling in well",
    )
    case = onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="final",
        due_on="2026-04-28",
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    final = case["reviews"][-1]
    with pytest.raises(RuleError):  # second scheduled final
        onboarding.schedule_review(
            store,
            ACTOR,
            case_id=case["id"],
            kind="final",
            due_on="2026-04-29",
            reviewer_staff_id=clinic["supervisor"]["id"],
        )
    with pytest.raises(ValidationError):  # extension needs new end
        onboarding.complete_review(
            store,
            ACTOR,
            final["id"],
            outcome="extended",
            held_on="2026-04-28",
            summary="more time on casework",
        )
    case = onboarding.complete_review(
        store,
        ACTOR,
        final["id"],
        outcome="extended",
        held_on="2026-04-28",
        summary="more time on casework",
        new_probation_ends_on="2026-06-02",
    )
    assert case["status"] == "extended" and case["probation_ends_on"] == "2026-06-02"


def test_completion_gates_and_withdraw(clinic):
    store = clinic["store"]
    starter, buddy, case = _starter(clinic)
    with pytest.raises(RuleError):  # tasks pending
        onboarding.complete_onboarding(store, ACTOR, case["id"], on="2026-04-01")
    case = _settle_mandatory(clinic, case)
    with pytest.raises(RuleError):  # no final review yet
        onboarding.complete_onboarding(store, ACTOR, case["id"], on="2026-04-01")
    case = onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="final",
        due_on="2026-04-28",
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    case = onboarding.complete_review(
        store,
        ACTOR,
        case["reviews"][-1]["id"],
        outcome="passed",
        held_on="2026-04-28",
        summary="ready",
    )
    done = onboarding.complete_onboarding(store, ACTOR, case["id"], on="2026-04-29")
    assert done["status"] == "completed" and done["tasks_complete_pct"] == 100
    with pytest.raises(StateError):
        onboarding.withdraw_onboarding(store, ACTOR, case["id"], reason="too late")


def test_withdraw_and_report(clinic):
    store = clinic["store"]
    starter, buddy, case = _starter(clinic)
    report = onboarding.onboarding_report(store, as_of="2026-03-01")
    assert report["totals"]["open"] == 1
    assert report["totals"]["overdue_tasks"] >= 4
    withdrawn = onboarding.withdraw_onboarding(
        store, ACTOR, case["id"], reason="starter resigned", on="2026-03-02"
    )
    assert withdrawn["status"] == "withdrawn"
    report = onboarding.onboarding_report(store, as_of="2026-05-01")
    assert report["totals"]["open"] == 0
