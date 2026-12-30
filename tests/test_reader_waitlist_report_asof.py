"""Past-day waitlist views keep that day's queue.

Hand numbers: one housing entry enqueued 2026-03-10 and offered
2026-04-05, another enqueued 2026-04-10. On 2026-03-31 only the
first entry existed and it was still waiting (21 days waited), so
the March report is waiting 1 / offered 0 and the March list holds
that one entry as waiting. On 2026-04-30 both entries exist, the
first offered and the second waiting, so the report is waiting 1 /
offered 1 with the longest wait since 2026-04-10 (20 days).
"""

from conftest import ACTOR, CHOICES, make_person

from casebridge import intakes, waitlist

WEIGHTS = dict(
    aging_points_per_day=2,
    aging_cap_days=90,
    eligibility_within_points=10,
    eligibility_borderline_points=0,
    eligibility_over_points=-20,
    eligibility_unassessed_points=0,
    urgency_low_points=10,
    urgency_normal_points=30,
    urgency_high_points=60,
    urgency_emergency_points=100,
)


def _screened(clinic, name, received_on):
    store = clinic["store"]
    person = make_person(store, name=name, income=100_000)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        urgency="normal",
        received_on=received_on,
        adverse_parties=[],
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    return intake


def test_waitlist_views_as_of_a_past_day_keep_that_days_queue(clinic):
    store = clinic["store"]
    march = _screened(clinic, "March Person", "2026-03-01")
    april = _screened(clinic, "April Person", "2026-04-01")
    waitlist.enqueue(store, ACTOR, intake_id=march["id"], enqueued_on="2026-03-10", **WEIGHTS)
    waitlist.enqueue(store, ACTOR, intake_id=april["id"], enqueued_on="2026-04-10", **WEIGHTS)
    offered = waitlist.offer_next(store, ACTOR, offered_on="2026-04-05", valid_days=30, **WEIGHTS)
    assert offered["person_name"] == "March Person"

    march_report = waitlist.waitlist_report(store, as_of="2026-03-31")
    assert len(march_report) == 1
    assert march_report[0]["waiting"] == 1
    assert march_report[0]["offered"] == 0
    assert march_report[0]["longest_waiting_since"] == "2026-03-10"
    assert march_report[0]["longest_wait_days"] == 21

    march_list = waitlist.list_waitlist(store, as_of="2026-03-31", **WEIGHTS)
    assert [entry["person_name"] for entry in march_list] == ["March Person"]
    assert march_list[0]["status"] == "waiting"
    assert march_list[0]["offered_on"] is None
    assert march_list[0]["days_waited"] == 21
    waiting_in_march = waitlist.list_waitlist(
        store, status="waiting", as_of="2026-03-31", **WEIGHTS
    )
    assert [entry["person_name"] for entry in waiting_in_march] == ["March Person"]

    april_report = waitlist.waitlist_report(store, as_of="2026-04-30")
    assert len(april_report) == 1
    assert april_report[0]["waiting"] == 1
    assert april_report[0]["offered"] == 1
    assert april_report[0]["longest_waiting_since"] == "2026-04-10"
    assert april_report[0]["longest_wait_days"] == 20
