"""Future-dated appointment outcomes and referrals are refused by name.

Hand calculation: an appointment 17 days ahead is one scheduled
appointment today. Marking it completed or no_show must record
nothing: it stays scheduled. Cancelling it is a plan change and
still works. A referral sent 17 days ahead must record nothing:
zero referrals, and the intake stays new. The same steps today
record once: a past appointment completes, and a referral sent
today with a follow-up 7 days ahead is one open referral.
"""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from casebridge import intakes, scheduling
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

TODAY = date.today()
FUTURE = TODAY + timedelta(days=17)


def make_intake(clinic):
    person = make_person(clinic["store"])
    intake = intakes.add_intake(
        clinic["store"],
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        received_on=(TODAY - timedelta(days=2)).isoformat(),
    )
    return person, intake


def book(clinic, person, intake, days):
    starts = datetime.combine(TODAY + timedelta(days=days), time(10, 0), tzinfo=timezone.utc)
    return scheduling.book_appointment(
        clinic["store"],
        ACTOR,
        person_id=person["id"],
        staff_id=clinic["attorney"]["id"],
        starts_at=starts.isoformat(),
        ends_at=(starts + timedelta(hours=1)).isoformat(),
        purpose="Advice",
        max_appointment_hours=4,
        intake_id=intake["id"],
    )


def test_future_appointment_outcome_and_referral_refused_by_name(clinic):
    store = clinic["store"]
    person, intake = make_intake(clinic)
    appointment = book(clinic, person, intake, 17)
    assert appointment["status"] == "scheduled"

    for outcome in ("completed", "no_show"):
        with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
            scheduling.resolve_appointment(store, ACTOR, appointment["id"], outcome=outcome)
    rows = scheduling.list_appointments(store)
    assert [(row["id"], row["status"]) for row in rows] == [(appointment["id"], "scheduled")]

    with pytest.raises(ValidationError, match="sent_on cannot be in the future"):
        scheduling.add_referral(
            store,
            ACTOR,
            organisation="Shelter",
            reason="Housing",
            sent_on=FUTURE.isoformat(),
            intake_id=intake["id"],
            follow_up_on=(FUTURE + timedelta(days=7)).isoformat(),
        )
    assert scheduling.list_referrals(store) == []

    cancelled = scheduling.resolve_appointment(store, ACTOR, appointment["id"], outcome="cancelled")
    assert cancelled["status"] == "cancelled"

    past = book(clinic, person, intake, -1)
    done = scheduling.resolve_appointment(store, ACTOR, past["id"], outcome="completed")
    assert done["status"] == "completed"

    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="Shelter",
        reason="Housing",
        sent_on=TODAY.isoformat(),
        intake_id=intake["id"],
        follow_up_on=(TODAY + timedelta(days=7)).isoformat(),
    )
    assert referral["status"] == "sent"
    assert referral["sent_on"] == TODAY.isoformat()
    assert len(scheduling.list_referrals(store)) == 1
