"""Past-day QA report stands on that day (money-seven case 11 class).

Hand calculation: one housing matter opened 2026-01-06. Its review is
scheduled and completed 2026-03-10 with 9 pass and 1 fail (pass rate
9/10 = 0.9), overall needs_improvement, and one corrective action due
2026-03-20. The 2026-03-31 report therefore reads: one
action_required review, item results pass 9 / fail 1, one overdue
action, no overdue reviews, housing 1 review with 1 below standard,
and no unreviewed open matters.

April then completes the action (2026-04-05), closes the review, and
schedules a second review for 2026-04-10 with its 10 pending items.
None of that may rewrite March: the March report must be identical.
The 2026-04-30 report reads one closed and one scheduled review,
pass 9 / fail 1 / pending 10, no overdue actions, and the April
review overdue (scheduled 2026-04-10, still scheduled).
"""

from casebridge import qa
from tests.conftest import ACTOR, make_matter


def test_past_day_qa_report_stands_on_that_day(clinic):
    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic)
    review = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-03-10",
    )
    for key in qa.DEFAULT_CHECKLIST:
        qa.record_item(
            store,
            ACTOR,
            review["id"],
            item_key=key,
            result="fail" if key == "deadlines_tracked" else "pass",
            on="2026-03-10",
        )
    action = qa.add_action(
        store,
        ACTOR,
        review["id"],
        description="Rebuild deadline list",
        owner_id=clinic["attorney"]["id"],
        due_on="2026-03-20",
    )
    qa.complete_review(
        store, ACTOR, review["id"], overall="needs_improvement", completed_on="2026-03-10"
    )

    march = qa.qa_report(store, as_of="2026-03-31")
    assert march["reviews_by_status"] == {"action_required": 1}
    assert march["item_results"] == {"fail": 1, "pass": 9}
    assert march["pass_rate"] == 0.9
    assert [entry["id"] for entry in march["overdue_actions"]] == [action["id"]]
    assert march["overdue_reviews"] == []
    assert march["by_issue_area"] == [{"issue_area": "housing", "reviews": 1, "below_standard": 1}]
    assert march["open_matters_never_reviewed"] == []

    qa.complete_action(store, ACTOR, action["id"], completed_on="2026-04-05")
    qa.close_review(store, ACTOR, review["id"])
    second = qa.schedule_review(
        store,
        ACTOR,
        matter_id=matter["id"],
        reviewer_id=clinic["supervisor"]["id"],
        scheduled_on="2026-04-10",
    )

    march_again = qa.qa_report(store, as_of="2026-03-31")
    # updated_at is a wall-clock stamp, not part of the day's standing.
    for report in (march, march_again):
        for entry in report["overdue_actions"] + report["overdue_reviews"]:
            entry.pop("updated_at")
    assert march_again == march

    april = qa.qa_report(store, as_of="2026-04-30")
    assert april["reviews_by_status"] == {"closed": 1, "scheduled": 1}
    assert april["item_results"] == {"fail": 1, "pass": 9, "pending": 10}
    assert april["pass_rate"] == 0.9
    assert april["overdue_actions"] == []
    assert [entry["id"] for entry in april["overdue_reviews"]] == [second["id"]]
    assert april["by_issue_area"] == march["by_issue_area"]
    assert april["open_matters_never_reviewed"] == []
