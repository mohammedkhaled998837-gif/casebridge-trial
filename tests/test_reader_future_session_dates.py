"""Future-dated session movements are refused by field name.

Hand calculation: a one-seat session 17 days ahead takes one booking
today and waitlists the second person at position 1. Booking with a
future booked_on, marking attendance, or completing that session
must record nothing: booked stays 1, waitlisted stays 1, and the
session stays scheduled. Cancelling a future booking is a plan
change and still promotes the waitlist. A session that started
yesterday completes once its one seat is marked attended.
"""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from casebridge import sessions
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

TODAY = date.today()
FUTURE = TODAY + timedelta(days=17)


def make_session(clinic, days):
    starts = datetime.combine(TODAY + timedelta(days=days), time(9, 0), tzinfo=timezone.utc)
    return sessions.create_session(
        clinic["store"],
        ACTOR,
        title=f"Clinic {days}",
        starts_at=starts.isoformat(),
        ends_at=(starts + timedelta(hours=3)).isoformat(),
        capacity=1,
        max_session_hours=8,
        issue_area="housing",
        lead_staff_id=clinic["attorney"]["id"],
    )


def test_future_session_movements_refused_by_name(clinic):
    store = clinic["store"]
    session = make_session(clinic, 17)
    first = make_person(store, name="First Person")
    second = make_person(store, name="Second Person")

    with pytest.raises(ValidationError, match="booked_on cannot be in the future"):
        sessions.book_session(
            store, ACTOR, session["id"], person_id=first["id"], booked_on=FUTURE.isoformat()
        )
    detail = sessions.get_session(store, session["id"])
    assert detail["booked_count"] == 0
    assert detail["waitlisted_count"] == 0

    booking = sessions.book_session(
        store, ACTOR, session["id"], person_id=first["id"], booked_on=TODAY.isoformat()
    )
    waiting = sessions.book_session(
        store, ACTOR, session["id"], person_id=second["id"], booked_on=TODAY.isoformat()
    )
    assert booking["status"] == "booked"
    assert (waiting["status"], waiting["waitlist_position"]) == ("waitlisted", 1)

    with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
        sessions.resolve_booking(store, ACTOR, booking["id"], outcome="attended")
    with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
        sessions.resolve_booking(store, ACTOR, booking["id"], outcome="no_show")
    with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
        sessions.complete_session(store, ACTOR, session["id"])
    detail = sessions.get_session(store, session["id"])
    assert detail["status"] == "scheduled"
    assert detail["booked_count"] == 1
    assert detail["waitlisted_count"] == 1

    cancelled = sessions.resolve_booking(store, ACTOR, booking["id"], outcome="cancelled")
    assert cancelled["promoted_booking_id"] == waiting["id"]

    past = make_session(clinic, -1)
    third = make_person(store, name="Third Person")
    seat = sessions.book_session(
        store,
        ACTOR,
        past["id"],
        person_id=third["id"],
        booked_on=(TODAY - timedelta(days=2)).isoformat(),
    )
    sessions.resolve_booking(store, ACTOR, seat["id"], outcome="attended")
    done = sessions.complete_session(store, ACTOR, past["id"])
    assert done["status"] == "completed"
