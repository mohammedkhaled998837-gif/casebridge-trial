"""Milestone progress as of a past day keeps that day's status.

Hand calculation: one milestone of weight 3, submitted
2026-04-10 and verified 2026-04-20. On 2026-03-31 it was still
pending, so completion is 0.0% and nothing awaits verification.
On 2026-04-15 it was submitted, so completion is still 0.0% and
one milestone awaits verification. On 2026-04-30 it is verified,
so completion is 100.0%. A dependent milestone is blocked on
2026-04-15 (dependency not yet verified) and unblocked on
2026-04-30.
"""

from casebridge import funding, grant_milestones, programmes
from tests.conftest import ACTOR


def test_progress_as_of_past_day_keeps_that_day_status(clinic):
    store = clinic["store"]
    programme = programmes.add_programme(
        store, ACTOR, name="Housing programme", issue_area="housing"
    )
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Trust",
        currency="EGP",
        amount_cents=5_000_000,
        ends_on="2026-12-31",
    )
    milestone = grant_milestones.add_milestone(
        store, ACTOR, grant_id=grant["id"], title="Q1 report", weight=3, due_on="2026-04-15"
    )
    dependent = grant_milestones.add_milestone(
        store,
        ACTOR,
        grant_id=grant["id"],
        title="Outcome report",
        weight=1,
        due_on="2026-06-01",
        depends_on_id=milestone["id"],
    )
    grant_milestones.submit_milestone(
        store,
        ACTOR,
        milestone["id"],
        evidence_ref="doc-1",
        submitted_by_staff_id=clinic["attorney"]["id"],
        on="2026-04-10",
    )
    grant_milestones.verify_milestone(
        store,
        ACTOR,
        milestone["id"],
        verified_by_staff_id=clinic["supervisor"]["id"],
        on="2026-04-20",
    )

    march = grant_milestones.grant_progress(store, grant["id"], as_of="2026-03-31")
    assert march["completion_pct"] == 0.0
    assert march["done_weight"] == 0
    assert march["awaiting_verification"] == []
    march_first = [m for m in march["milestones"] if m["id"] == milestone["id"]][0]
    assert march_first["status"] == "pending"
    assert march_first["submitted_on"] is None
    assert march_first["verified_on"] is None

    mid_april = grant_milestones.grant_progress(store, grant["id"], as_of="2026-04-15")
    assert mid_april["completion_pct"] == 0.0
    assert [m["id"] for m in mid_april["awaiting_verification"]] == [milestone["id"]]
    mid_dependent = [m for m in mid_april["milestones"] if m["id"] == dependent["id"]][0]
    assert mid_dependent["blocked_by"] == milestone["id"]

    end_april = grant_milestones.grant_progress(store, grant["id"], as_of="2026-04-30")
    # Verified weight 3 of total 4.
    assert end_april["completion_pct"] == 75.0
    assert end_april["done_weight"] == 3
    assert end_april["awaiting_verification"] == []
    end_dependent = [m for m in end_april["milestones"] if m["id"] == dependent["id"]][0]
    assert end_dependent["blocked_by"] is None

    report = grant_milestones.milestones_report(store, as_of="2026-03-31")
    assert report["totals"]["verified"] == 0
    assert report["totals"]["awaiting_verification"] == 0
