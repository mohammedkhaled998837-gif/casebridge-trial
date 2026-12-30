"""Journey report as of a past day keeps that day's events.

Hand calculation: a March touchpoint waits 10 days with friction 2,
an April touchpoint waits 40 days with friction 5. As of 2026-03-31
only the March one had happened: 1 touchpoint, mean wait 10.0, mean
friction 2.0, none high-friction. As of 2026-04-30 both count:
2 touchpoints, mean wait 25.0, mean friction 3.5, one high-friction.
The matter opened 2026-01-06 (intake 2026-01-05, so 1 day) and
closed 2026-04-15, 99 days after opening, so the March report has
no closed matter and the April report has one averaging 99.0 days.
"""

from casebridge import journey, matters
from tests.conftest import ACTOR, make_matter


def test_journey_report_as_of_past_day(clinic):
    store = clinic["store"]
    person, _intake, matter = make_matter(clinic)
    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-03-10",
        stage_name="waiting",
        wait_days=10,
        friction_score=2,
    )
    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on="2026-04-10",
        stage_name="waiting",
        wait_days=40,
        friction_score=5,
    )
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-04-15",
        reason="Advice completed",
        force_reason="Required documents waived for this report scenario",
    )

    march = journey.journey_report(store, as_of="2026-03-31")
    assert march["totals"]["touchpoints"] == 1
    assert march["totals"]["people_with_touchpoints"] == 1
    waiting = march["by_stage"][0]
    assert waiting["touchpoints"] == 1
    assert waiting["mean_wait_days"] == 10.0
    assert waiting["max_wait_days"] == 10
    assert waiting["mean_friction"] == 2.0
    assert waiting["high_friction"] == 0
    assert march["derived"]["intakes_opened_as_matters"] == 1
    assert march["derived"]["mean_days_intake_to_matter"] == 1.0
    assert march["derived"]["closed_matters"] == 0
    assert march["derived"]["mean_days_matter_open_to_close"] is None

    april = journey.journey_report(store, as_of="2026-04-30")
    assert april["totals"]["touchpoints"] == 2
    waiting = april["by_stage"][0]
    assert waiting["touchpoints"] == 2
    assert waiting["mean_wait_days"] == 25.0
    assert waiting["max_wait_days"] == 40
    assert waiting["mean_friction"] == 3.5
    assert waiting["high_friction"] == 1
    assert april["derived"]["closed_matters"] == 1
    assert april["derived"]["mean_days_matter_open_to_close"] == 99.0
