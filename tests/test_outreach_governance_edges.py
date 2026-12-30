"""Edge cases across outreach governance subsystems."""

import pytest

from casebridge import governance, outreach, qa, safeguarding
from casebridge.errors import NotFoundError, RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter
from tests.test_governance import seed_board
from tests.test_outreach import make_location


def test_outreach_lists_and_cancel(clinic):
    store = clinic["store"]
    loc = make_location(store)
    visit = outreach.schedule_visit(
        store,
        ACTOR,
        location_id=loc["id"],
        title="Clinic",
        starts_at="2026-02-01T09:00:00+00:00",
        ends_at="2026-02-01T12:00:00+00:00",
        max_visit_hours=12,
    )
    assert outreach.list_visits(store, status="planned")[0]["location_name"] == "Riverside Hall"
    assert outreach.list_locations(store, area="North")
    with pytest.raises(ValidationError):
        outreach.transition_visit(store, ACTOR, visit["id"], to_status="cancelled")
    cancelled = outreach.transition_visit(
        store, ACTOR, visit["id"], to_status="cancelled", reason="Venue closed"
    )
    assert cancelled["cancel_reason"] == "Venue closed"
    with pytest.raises(NotFoundError):
        outreach.deactivate_location(store, ACTOR, 999)
    outreach.deactivate_location(store, ACTOR, loc["id"])
    with pytest.raises(StateError):
        outreach.deactivate_location(store, ACTOR, loc["id"])
    with pytest.raises(RuleError):
        outreach.schedule_visit(
            store,
            ACTOR,
            location_id=loc["id"],
            title="Again",
            starts_at="2026-02-02T09:00:00+00:00",
            ends_at="2026-02-02T10:00:00+00:00",
            max_visit_hours=12,
        )


def test_qa_lists_and_action_states(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-02-01",
    )
    assert qa.list_reviews(store, status="scheduled")[0]["issue_area"] == "housing"
    action = qa.add_action(
        store,
        ACTOR,
        review["id"],
        description="Fix filing",
        owner_id=clinic["attorney"]["id"],
        due_on="2026-02-10",
    )
    qa.complete_action(store, ACTOR, action["id"], completed_on="2026-02-09")
    with pytest.raises(StateError):
        qa.complete_action(store, ACTOR, action["id"], completed_on="2026-02-09")
    with pytest.raises(ValidationError):
        qa.record_item(store, ACTOR, review["id"], item_key="nope", result="pass")
    with pytest.raises(ValidationError):
        qa.record_item(store, ACTOR, review["id"], item_key="identity_recorded", result="pending")


def test_safeguarding_list_and_closed_assign(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="other",
        summary="Concern",
        reported_on="2026-02-01",
        severity="medium",
        due_on="2026-02-08",
        assigned_to=sup,
    )
    rows = safeguarding.list_incidents(store, ACTOR, as_staff_id=sup, status="reported")
    assert len(rows) == 1
    safeguarding.transition_incident(
        store,
        ACTOR,
        incident["id"],
        as_staff_id=sup,
        to_status="closed",
        outcome="no_further_action",
        closed_on="2026-02-02",
    )
    with pytest.raises(StateError):
        safeguarding.assign_incident(store, ACTOR, incident["id"], as_staff_id=sup, assigned_to=sup)


def test_governance_retire_and_cancel(clinic):
    store = clinic["store"]
    chair, _treasurer, trustee = seed_board(store)
    governance.retire_board_member(store, ACTOR, trustee["id"])
    with pytest.raises(StateError):
        governance.retire_board_member(store, ACTOR, trustee["id"])
    meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="Board",
        starts_at="2026-02-01T18:00:00+00:00",
        ends_at="2026-02-01T20:00:00+00:00",
        quorum_required=1,
    )
    cancelled = governance.transition_meeting(
        store, ACTOR, meeting["id"], to_status="cancelled", reason="No quorum expected"
    )
    assert cancelled["status"] == "cancelled"
    with pytest.raises(StateError):
        governance.record_decision(
            store, ACTOR, meeting["id"], title="X", owner_staff_id=clinic["supervisor"]["id"]
        )
    assert governance.list_board_members(store, include_inactive=True)
    assert chair["role"] == "chair"
