"""Future-dated journey steps are refused by name (money-seven case 3).

Hand calculation: a seeded map (6 stages, total target 81 days) with a
future review date is a plan and stays allowed. Activating it 17 days
ahead must refuse ``on`` and leave it draft with no last-reviewed date;
a touchpoint 17 days ahead with wait 10 and friction 5 must refuse
``occurred_on`` and leave the person's journey at 0 touchpoints, wait
0, no mean friction, 0 high-friction. The same steps today record once:
map active reviewed today, 1 touchpoint, wait 10, mean friction 5.0,
1 high-friction. Retiring 17 days ahead also refuses ``on``.
"""

from datetime import date, timedelta

import pytest

from casebridge import journey
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

FUTURE = (date.today() + timedelta(days=17)).isoformat()
TODAY = date.today().isoformat()


def test_future_journey_steps_refused_by_name(clinic):
    store = clinic["store"]
    person = make_person(store)
    journey_map = journey.create_map(
        store,
        ACTOR,
        name="Housing client journey",
        issue_area="housing",
        owner_staff_id=clinic["supervisor"]["id"],
        review_on=FUTURE,
        seed_default_stages=True,
    )
    assert journey_map["status"] == "draft"
    assert journey_map["review_on"] == FUTURE

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        journey.transition_map(store, ACTOR, journey_map["id"], to_status="active", on=FUTURE)
    shown = journey.show_map(store, journey_map["id"])["map"]
    assert shown["status"] == "draft"
    assert shown["last_reviewed_on"] is None

    with pytest.raises(ValidationError, match="occurred_on cannot be in the future"):
        journey.record_touchpoint(
            store,
            ACTOR,
            person_id=person["id"],
            occurred_on=FUTURE,
            stage_name="advice_session",
            wait_days=10,
            friction_score=5,
        )
    timeline = journey.person_journey(store, person["id"])
    assert timeline["touchpoints"] == []
    assert timeline["total_wait_days"] == 0
    assert timeline["mean_friction"] is None
    assert timeline["high_friction_touchpoints"] == 0

    active = journey.transition_map(
        store, ACTOR, journey_map["id"], to_status="active", on=TODAY, review_on=FUTURE
    )
    assert active["status"] == "active"
    assert active["last_reviewed_on"] == TODAY
    assert active["review_on"] == FUTURE

    journey.record_touchpoint(
        store,
        ACTOR,
        person_id=person["id"],
        occurred_on=TODAY,
        stage_name="advice_session",
        wait_days=10,
        friction_score=5,
    )
    timeline = journey.person_journey(store, person["id"])
    assert len(timeline["touchpoints"]) == 1
    assert timeline["total_wait_days"] == 10
    assert timeline["mean_friction"] == 5.0
    assert timeline["high_friction_touchpoints"] == 1

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        journey.transition_map(store, ACTOR, journey_map["id"], to_status="retired", on=FUTURE)
    assert journey.show_map(store, journey_map["id"])["map"]["status"] == "active"
