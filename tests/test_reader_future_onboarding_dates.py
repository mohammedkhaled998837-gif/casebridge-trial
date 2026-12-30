"""Future-dated onboarding movements must not settle today.

Hand calculation: a case started 60 days ago seeds 6 mandatory
tasks, all pending. Completing them, passing the final review, or
completing/withdrawing the case 17 days in the future must be
refused by field name and record nothing: settled stays 0, the
final review stays unpassed, and the case stays in progress.
The same movements today settle exactly: 6 of 6 mandatory tasks,
final review passed, case completed today.
"""

from datetime import date, timedelta

import pytest

from casebridge import intakes, onboarding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_onboarding_movements_refused_by_name(clinic):
    store = clinic["store"]
    supervisor = clinic["supervisor"]["id"]
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on=(today - timedelta(days=60)).isoformat(),
        probation_ends_on=(today + timedelta(days=30)).isoformat(),
        manager_staff_id=supervisor,
    )
    assert case["mandatory_total"] == 6 and case["mandatory_settled"] == 0

    mandatory = [task for task in case["tasks"] if task["mandatory"]]
    for task in mandatory:
        with pytest.raises(ValidationError, match="on cannot be in the future"):
            onboarding.complete_task(
                store,
                ACTOR,
                task["id"],
                completed_by_staff_id=supervisor,
                on=future,
                evidence_note="filed",
            )

    case = onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="final",
        due_on=today.isoformat(),
        reviewer_staff_id=supervisor,
    )
    review_id = case["reviews"][-1]["id"]
    with pytest.raises(ValidationError, match="held_on cannot be in the future"):
        onboarding.complete_review(
            store, ACTOR, review_id, outcome="passed", held_on=future, summary="ready"
        )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        onboarding.complete_onboarding(store, ACTOR, case["id"], on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        onboarding.withdraw_onboarding(store, ACTOR, case["id"], reason="left", on=future)

    report = onboarding.onboarding_report(store, as_of=today.isoformat())
    assert report["totals"]["open"] == 1

    for task in mandatory:
        case = onboarding.complete_task(
            store,
            ACTOR,
            task["id"],
            completed_by_staff_id=supervisor,
            on=today.isoformat(),
            evidence_note="filed",
        )
    assert case["mandatory_settled"] == 6 and case["mandatory_pending"] == 0
    assert case["final_review_passed"] is False

    case = onboarding.complete_review(
        store, ACTOR, review_id, outcome="passed", held_on=today.isoformat(), summary="ready"
    )
    assert case["final_review_passed"] is True
    done = onboarding.complete_onboarding(store, ACTOR, case["id"], on=today.isoformat())
    assert done["status"] == "completed"
    assert done["completed_on"] == today.isoformat()
    assert done["tasks_complete_pct"] == 100
