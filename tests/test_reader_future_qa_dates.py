"""Future-dated QA review steps are refused by field name.

Hand calculation: the default checklist has 10 items. Scoring 9 pass
and 1 fail gives a pass rate of 9/10 = 0.9 and, with one corrective
action, moves the review to action_required. An action due 3 days
ago is the one overdue action today. Dating the item scoring, the
review completion, or the action completion 17 days ahead must not
start the review, finish it, or clear the overdue action today;
nothing is recorded on a refused date. Scheduling a review ahead
and an action due date stay plans.
"""

from datetime import date, timedelta

import pytest

from casebridge import qa
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def test_future_qa_steps_refused_by_name(clinic):
    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic)
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on=(today - timedelta(days=10)).isoformat(),
    )
    rid = review["id"]
    assert len(qa.qa_report(store)["overdue_reviews"]) == 1

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        qa.record_item(store, ACTOR, rid, item_key="identity_recorded", result="pass", on=future)
    refused = qa.get_review(store, rid)
    assert refused["status"] == "scheduled"
    assert refused["started_on"] is None
    assert refused["item_counts"] == {"pass": 0, "fail": 0, "not_applicable": 0, "pending": 10}

    for key in qa.DEFAULT_CHECKLIST:
        qa.record_item(
            store,
            ACTOR,
            rid,
            item_key=key,
            result="fail" if key == "deadlines_tracked" else "pass",
            on=today.isoformat(),
        )
    action = qa.add_action(
        store,
        ACTOR,
        rid,
        description="Fix deadline diary",
        owner_id=clinic["attorney"]["id"],
        due_on=(today - timedelta(days=3)).isoformat(),
    )
    assert len(qa.qa_report(store)["overdue_actions"]) == 1

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        qa.complete_review(store, ACTOR, rid, overall="needs_improvement", completed_on=future)
    refused = qa.get_review(store, rid)
    assert refused["status"] == "in_progress"
    assert refused["completed_on"] is None

    with pytest.raises(ValidationError, match="completed_on cannot be in the future"):
        qa.complete_action(store, ACTOR, action["id"], completed_on=future)
    assert len(qa.qa_report(store)["overdue_actions"]) == 1

    done = qa.complete_review(
        store, ACTOR, rid, overall="needs_improvement", completed_on=today.isoformat()
    )
    assert done["status"] == "action_required"
    assert done["completed_on"] == today.isoformat()
    assert done["pass_rate"] == 0.9

    completed = qa.complete_action(store, ACTOR, action["id"], completed_on=today.isoformat())
    assert completed["status"] == "completed"
    assert completed["completed_on"] == today.isoformat()
    assert qa.qa_report(store)["overdue_actions"] == []

    closed = qa.close_review(store, ACTOR, rid)
    assert closed["status"] == "closed"
