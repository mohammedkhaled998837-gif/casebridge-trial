"""A future agency booking cannot be confirmed or resolved early.

Hand totals: rate 6125 cents/hour, a 90-minute booking bills 2 whole
hours, so the estimate is 12250. Completing it today by naming a
moment after its future end used to record it completed with an
invoiced 11900 in today's completed cost. Now the future ``at`` is
refused by name for confirm, complete and cancel alike, the booking
stays confirmed, committed cost stays 12250 and completed cost 0.
A booking that really happened yesterday still completes at 11900.
"""

from datetime import datetime, timedelta, timezone

import pytest

from casebridge import interpreter_bookings
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def _booking(clinic, start):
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
    return interpreter_bookings.request_booking(
        store,
        ACTOR,
        agency_id=agency["id"],
        language="ar",
        requested_by_staff_id=clinic["attorney"]["id"],
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(minutes=90)).isoformat(),
        max_booking_hours=12,
    )


def test_future_booking_cannot_complete_today(clinic):
    store = clinic["store"]
    start = (datetime.now(timezone.utc) + timedelta(days=17)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    booking = _booking(clinic, start)
    assert booking["cost_cents"] == 12_250  # 2 billable hours at 6125

    with pytest.raises(ValidationError, match="at cannot be in the future"):
        interpreter_bookings.confirm_booking(
            store,
            ACTOR,
            booking["id"],
            interpreter_name="Layla Haddad",
            confirmation_ref="REF-1",
            at=(start - timedelta(days=1)).isoformat(),
        )
    confirmed = interpreter_bookings.confirm_booking(
        store, ACTOR, booking["id"], interpreter_name="Layla Haddad", confirmation_ref="REF-1"
    )
    assert confirmed["status"] == "confirmed"

    with pytest.raises(ValidationError, match="at cannot be in the future"):
        interpreter_bookings.resolve_booking(
            store,
            ACTOR,
            booking["id"],
            outcome="completed",
            at=(start + timedelta(minutes=95)).isoformat(),
            cost_cents=11_900,
        )
    with pytest.raises(ValidationError, match="at cannot be in the future"):
        interpreter_bookings.resolve_booking(
            store,
            ACTOR,
            booking["id"],
            outcome="cancelled",
            reason="client cancelled",
            at=(start - timedelta(days=1)).isoformat(),
        )

    report = interpreter_bookings.agency_report(store)
    assert report["totals"]["completed"] == 0
    assert report["totals"]["completed_cost_cents"] == 0
    assert report["totals"]["committed_cost_cents"] == 12_250


def test_past_booking_still_completes(clinic):
    store = clinic["store"]
    start = (datetime.now(timezone.utc) - timedelta(days=1)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    booking = _booking(clinic, start)
    interpreter_bookings.confirm_booking(
        store,
        ACTOR,
        booking["id"],
        interpreter_name="Layla Haddad",
        confirmation_ref="REF-1",
        at=(start - timedelta(days=1)).isoformat(),
    )
    done = interpreter_bookings.resolve_booking(
        store,
        ACTOR,
        booking["id"],
        outcome="completed",
        at=(start + timedelta(minutes=95)).isoformat(),
        cost_cents=11_900,
    )
    assert done["status"] == "completed"
    assert done["cost_cents"] == 11_900
