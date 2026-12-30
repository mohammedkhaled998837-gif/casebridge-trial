"""Future-dated waitlist steps are refused by field name.

Hand calculation: intake received 29 days ago, enqueued 10 days ago
with normal urgency (30) + aging 10 days x 2 (20) + within band
(10) = score 60, days_waited 10. An offer made today with 7 valid
days expires today + 7. Enqueue, offer, expiry sweep and acceptance
dated 17 days ahead must all be refused and record nothing; the
same steps dated today record once.
"""

from datetime import date, timedelta

import pytest
from conftest import ACTOR, CHOICES, make_person

from casebridge import intakes, waitlist
from casebridge.errors import ValidationError

WEIGHTS = {
    "aging_points_per_day": 2,
    "aging_cap_days": 90,
    "eligibility_within_points": 10,
    "eligibility_borderline_points": 0,
    "eligibility_over_points": -20,
    "eligibility_unassessed_points": 0,
    "urgency_low_points": 10,
    "urgency_normal_points": 30,
    "urgency_high_points": 60,
    "urgency_emergency_points": 100,
}


def test_future_waitlist_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    person = make_person(store, income=100_000)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        received_on=(today - timedelta(days=29)).isoformat(),
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )

    with pytest.raises(ValidationError, match="enqueued_on cannot be in the future"):
        waitlist.enqueue(store, ACTOR, intake_id=intake["id"], enqueued_on=future, **WEIGHTS)
    assert waitlist.waitlist_report(store) == []

    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on=(today - timedelta(days=10)).isoformat(),
        **WEIGHTS,
    )
    assert entry["status"] == "waiting"
    ranked = waitlist.list_waitlist(store, as_of=today.isoformat(), **WEIGHTS)
    assert ranked[0]["days_waited"] == 10
    assert ranked[0]["score"] == 60

    with pytest.raises(ValidationError, match="offered_on cannot be in the future"):
        waitlist.offer_next(store, ACTOR, offered_on=future, valid_days=7, **WEIGHTS)
    ranked = waitlist.list_waitlist(store, as_of=today.isoformat(), **WEIGHTS)
    assert [e["status"] for e in ranked] == ["waiting"]

    offer = waitlist.offer_next(store, ACTOR, offered_on=today.isoformat(), valid_days=7, **WEIGHTS)
    assert offer["status"] == "offered"
    assert offer["offer_expires_on"] == (today + timedelta(days=7)).isoformat()

    with pytest.raises(ValidationError, match="as_of cannot be in the future"):
        waitlist.expire_offers(store, ACTOR, as_of=future)
    with pytest.raises(ValidationError, match="opened_on cannot be in the future"):
        waitlist.accept_offer(
            store,
            ACTOR,
            entry["id"],
            title="Future matter",
            opened_on=(today + timedelta(days=3)).isoformat(),
            **WEIGHTS,
        )
    ranked = waitlist.list_waitlist(store, as_of=today.isoformat(), **WEIGHTS)
    assert [e["status"] for e in ranked] == ["offered"]

    result = waitlist.accept_offer(
        store,
        ACTOR,
        entry["id"],
        title="Offered matter",
        opened_on=today.isoformat(),
        lead_staff_id=clinic["attorney"]["id"],
        **WEIGHTS,
    )
    assert result["status"] == "accepted"
    assert result["matter"]["title"] == "Offered matter"
