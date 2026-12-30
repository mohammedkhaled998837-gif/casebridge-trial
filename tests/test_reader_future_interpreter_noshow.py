"""A booking that has not started cannot be recorded no-show today.

Hand totals: rate 6125 cents/hour, a 90-minute booking bills 2 whole
hours, so the estimate is 12250. Marking a booking 17 days ahead
no-show today used to accept it, clearing the 12250 committed cost
and showing a 100% no-show rate for a session that never happened.
Now it is refused naming starts_at, nothing is recorded, committed
stays 12250 and no-shows stay 0. Cancelling the future booking is a
plan and still passes; a booking yesterday still records no-show.
"""

from datetime import datetime, timedelta, timezone

import pytest

from casebridge import interpreter_bookings
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _confirmed(clinic, start):
    store = clinic["store"]
    agency = interpreter_bookings.add_agency(
        store,
        ACTOR,
        code="LINGUA",
        name="Lingua Agency",
        languages="ar",
        modes="in_person",
        hourly_rate_cents=6_125,
    )
    booking = interpreter_bookings.request_booking(
        store,
        ACTOR,
        agency_id=agency["id"],
        language="ar",
        requested_by_staff_id=clinic["attorney"]["id"],
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(minutes=90)).isoformat(),
        max_booking_hours=12,
    )
    assert booking["cost_cents"] == 12_250  # 2 billable hours at 6125
    interpreter_bookings.confirm_booking(
        store,
        ACTOR,
        booking["id"],
        interpreter_name="Layla Haddad",
        confirmation_ref="REF-1",
        at=min(datetime.now(timezone.utc), start - timedelta(days=1)).isoformat(),
    )
    return booking


def test_future_booking_cannot_be_no_show_today(clinic):
    store = clinic["store"]
    start = (datetime.now(timezone.utc) + timedelta(days=17)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    booking = _confirmed(clinic, start)

    with pytest.raises(ValidationError, match="starts_at .* has not happened yet"):
        interpreter_bookings.resolve_booking(store, ACTOR, booking["id"], outcome="no_show")

    totals = interpreter_bookings.agency_report(store)["totals"]
    assert totals["confirmed"] == 1
    assert totals["no_shows"] == 0
    assert totals["committed_cost_cents"] == 12_250

    cancelled = interpreter_bookings.resolve_booking(
        store, ACTOR, booking["id"], outcome="cancelled", reason="client cancelled"
    )
    assert cancelled["status"] == "cancelled"
    assert cancelled["cost_cents"] == 0


def test_past_booking_still_records_no_show(clinic):
    store = clinic["store"]
    start = (datetime.now(timezone.utc) - timedelta(days=1)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    booking = _confirmed(clinic, start)
    done = interpreter_bookings.resolve_booking(store, ACTOR, booking["id"], outcome="no_show")
    assert done["status"] == "no_show"
    assert done["cost_cents"] == 12_250
