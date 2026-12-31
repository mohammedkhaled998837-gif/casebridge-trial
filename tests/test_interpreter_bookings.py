"""Agency interpreter bookings: coverage, confirmation, overlap, cost."""

import pytest

from casebridge import interpreter_bookings
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR

START = "2026-12-05T10:00:00+00:00"
END = "2026-12-05T11:30:00+00:00"


def _agency(store, **kw):
    defaults = dict(
        code="LINGUA",
        name="Lingua Agency",
        languages="ar,ur,pl",
        modes="in_person,phone",
        contact="SECRET-CONTACT",
        hourly_rate_cents=6_000,
    )
    defaults.update(kw)
    return interpreter_bookings.add_agency(store, ACTOR, **defaults)


def _request(clinic, agency, **kw):
    defaults = dict(
        agency_id=agency["id"],
        language="ar",
        mode="in_person",
        requested_by_staff_id=clinic["attorney"]["id"],
        starts_at=START,
        ends_at=END,
    )
    defaults.update(kw)
    return interpreter_bookings.request_booking(
        clinic["store"], ACTOR, max_booking_hours=12, **defaults
    )


def test_request_estimates_whole_hour_cost(clinic):
    agency = _agency(clinic["store"])
    booking = _request(clinic, agency)
    assert booking["status"] == "requested"
    assert booking["duration_minutes"] == 90
    assert booking["cost_cents"] == 12_000  # 2 billable hours at 6000


def test_coverage_guards(clinic):
    agency = _agency(clinic["store"])
    with pytest.raises(RuleError, match="does not cover language"):
        _request(clinic, agency, language="fr")
    with pytest.raises(RuleError, match="does not cover mode"):
        _request(clinic, agency, mode="video")
    with pytest.raises(ValidationError):
        _request(clinic, agency, ends_at=START)


def test_confirm_overlap_and_complete(clinic):
    store = clinic["store"]
    agency = _agency(store)
    first = _request(clinic, agency)
    second = _request(
        clinic,
        agency,
        language="ur",
        starts_at="2026-12-05T11:00:00+00:00",
        ends_at="2026-12-05T12:00:00+00:00",
    )
    confirmed = interpreter_bookings.confirm_booking(
        store,
        ACTOR,
        first["id"],
        interpreter_name="Layla Haddad",
        confirmation_ref="SECRET-REF",
        at="2026-12-04T09:00:00+00:00",
    )
    assert confirmed["status"] == "confirmed"
    with pytest.raises(RuleError, match="already confirmed"):
        interpreter_bookings.confirm_booking(
            store, ACTOR, second["id"], interpreter_name="layla  haddad", confirmation_ref="REF-2"
        )
    done = interpreter_bookings.resolve_booking(
        store,
        ACTOR,
        first["id"],
        outcome="completed",
        at="2026-12-05T11:35:00+00:00",
        cost_cents=11_500,
    )
    assert done["cost_cents"] == 11_500
    earlier = interpreter_bookings.agency_report(store, as_of="2026-12-05T11:34:00+00:00")
    assert earlier["totals"]["completed_cost_cents"] == 0
    assert earlier["bookings"][0]["status"] == "confirmed"
    assert earlier["bookings"][0]["cost_cents"] == 12000
    report = interpreter_bookings.agency_report(store, as_of="2026-12-06T09:00:00+00:00")
    assert "Layla" not in str(report)
    assert "SECRET-REF" not in str(report)
    assert report["totals"]["completed_cost_cents"] == 11_500
    assert report["totals"]["past_unresolved"] == 1  # second never confirmed


def test_cancel_no_show_and_agency_transition(clinic):
    store = clinic["store"]
    agency = _agency(store)
    booking = _request(clinic, agency)
    with pytest.raises(RuleError, match="only a confirmed"):
        interpreter_bookings.resolve_booking(store, ACTOR, booking["id"], outcome="no_show")
    with pytest.raises(RuleError, match="live booking"):
        interpreter_bookings.transition_agency(store, ACTOR, agency["id"], to_status="suspended")
    with pytest.raises(ValidationError, match="requires a reason"):
        interpreter_bookings.resolve_booking(store, ACTOR, booking["id"], outcome="cancelled")
    cancelled = interpreter_bookings.resolve_booking(
        store,
        ACTOR,
        booking["id"],
        outcome="cancelled",
        reason="client cancelled",
        at="2026-12-04T09:00:00+00:00",
    )
    assert cancelled["cost_cents"] == 0
    suspended = interpreter_bookings.transition_agency(
        store, ACTOR, agency["id"], to_status="suspended"
    )
    assert suspended["status"] == "suspended"
    with pytest.raises(StateError):
        _request(clinic, agency)
