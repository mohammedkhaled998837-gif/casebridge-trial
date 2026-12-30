import pytest

from casebridge import qa
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, make_matter


def test_reviewer_independence_and_duplicate_open(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    with pytest.raises(RuleError):
        qa.schedule_review(
            store,
            ACTOR,
            matter_id=matter["id"],
            reviewer_id=clinic["attorney"]["id"],
            scheduled_on="2026-02-01",
        )
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-02-01",
    )
    assert len(review["items"]) == len(qa.DEFAULT_CHECKLIST)
    with pytest.raises(RuleError):
        qa.schedule_review(
            store,
            ACTOR,
            matter_id=matter["id"],
            reviewer_id=clinic["supervisor"]["id"],
            scheduled_on="2026-02-02",
        )


def test_failed_items_require_actions_then_close(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-02-01",
    )
    rid = review["id"]
    for key, _label in qa.DEFAULT_CHECKLIST.items():
        qa.record_item(
            store,
            ACTOR,
            rid,
            item_key=key,
            result="fail" if key == "deadlines_tracked" else "pass",
            on="2026-02-01",
        )
    with pytest.raises(RuleError):
        qa.complete_review(
            store, ACTOR, rid, overall="needs_improvement", completed_on="2026-02-01"
        )
    action = qa.add_action(
        store,
        ACTOR,
        rid,
        description="Rebuild deadline list",
        owner_id=clinic["attorney"]["id"],
        due_on="2026-02-10",
    )
    done = qa.complete_review(
        store, ACTOR, rid, overall="needs_improvement", completed_on="2026-02-01"
    )
    assert done["status"] == "action_required"
    assert done["pass_rate"] == pytest.approx(0.9)
    with pytest.raises(RuleError):
        qa.close_review(store, ACTOR, rid)
    qa.complete_action(store, ACTOR, action["id"], completed_on="2026-02-09")
    assert qa.close_review(store, ACTOR, rid)["status"] == "closed"
    with pytest.raises(StateError):
        qa.record_item(store, ACTOR, rid, item_key="identity_recorded", result="pass")


def test_pending_blocks_completion_and_report(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-01-20",
    )
    with pytest.raises(RuleError):
        qa.complete_review(store, ACTOR, review["id"], overall="good", completed_on="2026-01-21")
    report = qa.qa_report(store, as_of="2026-02-01")
    assert report["overdue_reviews"][0]["id"] == review["id"]
    assert report["open_matters_never_reviewed"] == []


def test_schedule_sample_oldest_first_skips_own(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    result = qa.schedule_sample(
        store, ACTOR, reviewer_id=clinic["supervisor"]["id"], scheduled_on="2026-02-01", limit=5
    )
    assert result["scheduled"] == 1
    again = qa.schedule_sample(
        store, ACTOR, reviewer_id=clinic["supervisor"]["id"], scheduled_on="2026-02-01", limit=5
    )
    assert again["scheduled"] == 0  # already has an open review
    assert matter["id"]


def test_custom_checklist_item(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-02-01",
    )
    updated = qa.add_custom_item(
        store, ACTOR, review["id"], item_key="funding_code", label="Funding code recorded"
    )
    assert updated["items"][-1]["item_key"] == "funding_code"
    with pytest.raises(RuleError):
        qa.add_custom_item(store, ACTOR, review["id"], item_key="funding_code", label="Duplicate")
