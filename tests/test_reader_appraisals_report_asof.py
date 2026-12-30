"""Past-day appraisal report keeps that day's standing.

Hand numbers: one cycle from 2025-04-01, one appraisal. On
2026-03-31 it is unfinished with no rating. The self-review is
2026-04-01 and the review is held 2026-04-10 with rating meets,
then completed. March must still read unfinished 1, completed 0,
meets 0 after April; April reads completed 1, meets 1. A cycle
whose period starts 2026-04-01 is absent from March entirely.
"""

from casebridge import appraisals
from tests.conftest import ACTOR


def test_april_review_does_not_rewrite_march(clinic):
    store = clinic["store"]
    cycle = appraisals.add_cycle(
        store,
        ACTOR,
        code="FY26",
        title="FY26 appraisals",
        period_start="2025-04-01",
        period_end="2026-03-31",
        due_on="2026-04-30",
    )
    appraisals.transition_cycle(store, ACTOR, cycle["id"], to_status="open")
    appraisal = appraisals.schedule_appraisal(
        store,
        ACTOR,
        cycle_id=cycle["id"],
        staff_id=clinic["attorney"]["id"],
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    march = appraisals.appraisals_report(store, as_of="2026-03-31")
    assert march["totals"]["unfinished_appraisals"] == 1
    assert march["totals"]["completed_appraisals"] == 0
    assert march["rating_counts"]["meets"] == 0

    appraisals.submit_self_review(store, ACTOR, appraisal["id"], on="2026-04-01")
    appraisals.hold_appraisal(
        store, ACTOR, appraisal["id"], rating="meets", held_on="2026-04-10", summary="Solid year"
    )
    appraisals.complete_appraisal(store, ACTOR, appraisal["id"])
    next_cycle = appraisals.add_cycle(
        store,
        ACTOR,
        code="FY27",
        title="FY27 appraisals",
        period_start="2026-04-01",
        period_end="2027-03-31",
        due_on="2027-04-30",
    )
    appraisals.transition_cycle(store, ACTOR, next_cycle["id"], to_status="open")

    march = appraisals.appraisals_report(store, as_of="2026-03-31")
    assert march["totals"]["cycles"] == 1
    assert march["totals"]["unfinished_appraisals"] == 1
    assert march["totals"]["completed_appraisals"] == 0
    assert march["rating_counts"]["meets"] == 0
    unfinished = march["unfinished_appraisals"][0]
    assert unfinished["status"] == "scheduled"
    assert unfinished["self_review_on"] is None
    assert unfinished["held_on"] is None
    assert unfinished["overall_rating"] is None
    assert unfinished["summary"] == ""

    april = appraisals.appraisals_report(store, as_of="2026-04-30")
    assert april["totals"]["cycles"] == 2
    assert april["totals"]["completed_appraisals"] == 1
    assert april["rating_counts"]["meets"] == 1
    assert [c["code"] for c in appraisals.list_cycles(store, as_of="2026-03-31")] == ["FY26"]
