"""Past-day onboarding report keeps that day's cases and tasks.

Hand numbers: Nia starts 2026-03-02, probation to 2026-06-02.
Template dues from 03-02: IT +3, contract/payroll/buddy +7,
systems +14, safeguarding/confidentiality/shadowing +30 (=04-01).
On 2026-03-31 five tasks are overdue (all but the three +30),
six mandatory are pending, and the case is open. In April every
mandatory task completes (04-10), the final review passes and the
case completes (04-15), and Omar starts (04-20). March's report
must not move: one case, open, none completed, five overdue.
"""

from casebridge import intakes, onboarding
from tests.conftest import ACTOR


def test_past_day_onboarding_report_keeps_that_day(clinic):
    store = clinic["store"]
    supervisor = clinic["supervisor"]["id"]
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-03-02",
        probation_ends_on="2026-06-02",
        manager_staff_id=supervisor,
    )
    march = onboarding.onboarding_report(store, as_of="2026-03-31")
    assert march["totals"]["cases"] == 1
    assert march["totals"]["open"] == 1
    assert march["totals"]["completed"] == 0
    assert march["totals"]["overdue_tasks"] == 5
    assert march["cases"][0]["mandatory_pending"] == 6

    for task in case["tasks"]:
        if task["mandatory"]:
            onboarding.complete_task(
                store,
                ACTOR,
                task["id"],
                completed_by_staff_id=supervisor,
                on="2026-04-10",
                evidence_note="filed",
            )
    scheduled = onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="final",
        due_on="2026-03-20",
        reviewer_staff_id=supervisor,
    )
    onboarding.complete_review(
        store, ACTOR, scheduled["reviews"][-1]["id"], outcome="passed", held_on="2026-04-15"
    )
    onboarding.complete_onboarding(store, ACTOR, case["id"], on="2026-04-15")
    second = intakes.add_staff(
        store, ACTOR, name="Omar Two", role="paralegal", languages="en", capacity=20
    )
    onboarding.start_onboarding(
        store, ACTOR, staff_id=second["id"], start_on="2026-04-20", probation_ends_on="2026-07-20"
    )

    march = onboarding.onboarding_report(store, as_of="2026-03-31")
    assert march["totals"]["cases"] == 1
    assert march["totals"]["open"] == 1
    assert march["totals"]["completed"] == 0
    assert march["totals"]["overdue_tasks"] == 5
    assert march["totals"]["overdue_reviews"] == 1
    only = march["cases"][0]
    assert only["status"] == "in_progress"
    assert only["completed_on"] is None
    assert only["mandatory_pending"] == 6
    assert only["final_review_passed"] is False
    assert onboarding.list_cases(store, status="completed", as_of="2026-03-31") == []
    assert len(onboarding.list_cases(store, status="in_progress", as_of="2026-03-31")) == 1

    april = onboarding.onboarding_report(store, as_of="2026-04-30")
    assert april["totals"]["cases"] == 2
    assert april["totals"]["open"] == 1
    assert april["totals"]["completed"] == 1
