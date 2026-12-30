"""DSE assessments: independent assessor, actions and review report."""

import pytest

from casebridge import dse
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_assessment_actions_and_completion(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    with pytest.raises(RuleError):  # self-assessment refused
        dse.add_assessment(
            store, ACTOR, staff_id=attorney, assessed_by_staff_id=attorney, review_interval_days=365
        )
    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=attorney,
        assessed_by_staff_id=supervisor,
        assessed_on="2026-01-05",
        review_interval_days=365,
        workstation_code="WS-1",
        outcome="actions_required",
        health_detail="secret health note",
    )
    assert assessment["review_due_on"] == "2027-01-05"
    with pytest.raises(ValidationError):  # due before assessment
        dse.add_action(
            store,
            ACTOR,
            assessment["id"],
            title="Monitor riser",
            owner_staff_id=supervisor,
            due_on="2026-01-01",
        )
    action = dse.add_action(
        store,
        ACTOR,
        assessment["id"],
        title="Monitor riser",
        owner_staff_id=supervisor,
        due_on="2026-01-20",
    )
    listed = dse.list_assessments(store, staff_id=attorney)
    assert listed[0]["open_actions"] == 1
    assert "secret health note" not in str(listed)
    done = dse.complete_action(store, ACTOR, action["id"], completed_on="2026-01-25")
    assert done["status"] == "completed" and done["days_late"] == 5
    with pytest.raises(StateError):
        dse.complete_action(store, ACTOR, action["id"], completed_on="2026-01-26")
    report = dse.dse_report(store, as_of="2026-02-01")
    assert report["totals"]["assessed_staff"] == 1
    assert report["totals"]["never_assessed"] == 1  # supervisor
    assert "secret health note" not in str(report)


def test_overdue_actions_review_and_cancel(clinic):
    store = clinic["store"]
    attorney, supervisor = clinic["attorney"]["id"], clinic["supervisor"]["id"]
    assessment = dse.add_assessment(
        store,
        ACTOR,
        staff_id=supervisor,
        assessed_by_staff_id=attorney,
        assessed_on="2025-01-10",
        review_interval_days=365,
        outcome="unsatisfactory",
    )
    action = dse.add_action(
        store,
        ACTOR,
        assessment["id"],
        title="Replace chair",
        owner_staff_id=attorney,
        due_on="2025-02-01",
    )
    report = dse.dse_report(store, as_of="2026-02-01")
    assert report["totals"]["review_overdue"] == 1
    assert report["totals"]["overdue_actions"] == 1
    cancelled = dse.cancel_action(store, ACTOR, action["id"], note="chair replaced via IT")
    assert cancelled["status"] == "cancelled"
    actions = dse.list_actions(store, status="cancelled", as_of="2026-02-01")
    assert [a["id"] for a in actions] == [action["id"]]
    assert actions[0]["overdue"] is False
    with pytest.raises(ValidationError):  # backdated reassessment
        dse.add_assessment(
            store,
            ACTOR,
            staff_id=supervisor,
            assessed_by_staff_id=attorney,
            assessed_on="2025-01-01",
            review_interval_days=365,
        )
    with pytest.raises(ValidationError):
        dse.list_assessments(store, outcome="fine")
