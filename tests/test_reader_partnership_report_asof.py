"""A past-day partnership report stands on that day.

Hand calculation: an MOU signed 2026-01-05, active from 2026-01-06,
ending 2026-04-01 with review due 2026-02-01, one protocol review
due 2026-02-10 and one commitment due 2026-02-15. On 2026-03-01 it
is active, expiring soon, review overdue, one protocol review
overdue and one commitment overdue and open. Completing the
commitment on 2026-04-10 must not rewrite March: the commitment
was still open and overdue then, and only April shows it done.
A second MOU signed 2026-04-20 was still a draft on 2026-03-01,
with no signed day shown and no review overdue.
"""

from casebridge import partners, partnerships
from tests.conftest import ACTOR


def test_partnership_report_keeps_past_day(clinic):
    store = clinic["store"]
    partner = partners.add_partner(
        store,
        ACTOR,
        organisation="Housing Advice Alliance",
        issue_areas="housing",
        response_target_days=7,
    )
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="Joint housing clinic",
        starts_on="2026-01-01",
        ends_on="2026-04-01",
        review_on="2026-02-01",
    )
    partnerships.add_protocol(
        store,
        ACTOR,
        mou_id=mou["id"],
        title="Escalation",
        area="escalation",
        review_on="2026-02-10",
    )
    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on="2026-01-05")
    partnerships.transition_mou(store, ACTOR, mou["id"], "active", on="2026-01-06")
    commitment = partnerships.add_commitment(
        store, ACTOR, mou_id=mou["id"], title="Monthly joint review", due_on="2026-02-15"
    )
    march = partnerships.partnership_report(store, as_of="2026-03-01")
    assert march["totals"] == {
        "mous": 1,
        "active": 1,
        "expiring_soon": 1,
        "review_overdue": 1,
        "overdue_commitments": 1,
        "protocols_review_overdue": 1,
    }
    assert march["mous"][0]["commitments_by_status"] == {"open": 1}

    partnerships.complete_commitment(
        store, ACTOR, commitment["id"], evidence_note="Minutes filed", on="2026-04-10"
    )
    later = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="Later MOU",
        starts_on="2026-05-01",
        review_on="2026-02-01",
    )
    partnerships.transition_mou(store, ACTOR, later["id"], "signed", on="2026-04-20")

    march_after = partnerships.partnership_report(store, as_of="2026-03-01")
    rows = {row["id"]: row for row in march_after["mous"]}
    assert rows[mou["id"]]["status"] == "active"
    assert rows[mou["id"]]["overdue_commitments"] == 1
    assert rows[mou["id"]]["commitments_by_status"] == {"open": 1}
    assert rows[mou["id"]]["expiring_soon"] is True
    assert rows[mou["id"]]["review_overdue"] is True
    assert rows[later["id"]]["status"] == "draft"
    assert rows[later["id"]]["signed_on"] is None
    assert rows[later["id"]]["review_overdue"] is False
    assert march_after["totals"]["overdue_commitments"] == 1

    april = partnerships.partnership_report(store, as_of="2026-04-30")
    april_rows = {row["id"]: row for row in april["mous"]}
    assert april_rows[mou["id"]]["commitments_by_status"] == {"done": 1}
    assert april_rows[mou["id"]]["overdue_commitments"] == 0
    assert april_rows[later["id"]]["status"] == "signed"
    assert april_rows[later["id"]]["signed_on"] == "2026-04-20"


def test_back_entered_mou_stays_on_follow_up_list(clinic):
    """An MOU filed after its period started still shows its dates.

    Hand calculation: period 2026-01-01 to 2026-04-01, review due
    2026-02-01, signed and activated when filed on 2026-06-01. The
    2026-03-01 report must still flag it active, expiring within
    90 days (31 days to 1 April) and review overdue, or the expiry
    and review are lost to the coordinator.
    """
    store = clinic["store"]
    partner = partners.add_partner(
        store, ACTOR, organisation="Alliance", issue_areas="housing", response_target_days=7
    )
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="Filed late",
        starts_on="2026-01-01",
        ends_on="2026-04-01",
        review_on="2026-02-01",
    )
    partnerships.add_protocol(store, ACTOR, mou_id=mou["id"], title="Referrals")
    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on="2026-06-01")
    partnerships.transition_mou(store, ACTOR, mou["id"], "active", on="2026-06-01")
    march = partnerships.partnership_report(store, as_of="2026-03-01")
    row = march["mous"][0]
    assert row["status"] == "active"
    assert row["expiring_soon"] is True
    assert row["review_overdue"] is True
    assert march["totals"]["active"] == 1
