from datetime import date

import pytest

from casebridge import digital, premises
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, make_person


def make_session(store, **kw):
    return digital.schedule_session(
        store,
        ACTOR,
        title="Email basics",
        starts_at="2027-01-10T10:00+00:00",
        ends_at="2027-01-10T12:00+00:00",
        topic="email",
        capacity=2,
        **kw,
    )


def test_session_clashes(store, clinic):
    site = premises.add_premises(store, ACTOR, name="Hub")
    make_session(store, premises_id=site["id"], lead_staff_id=clinic["attorney"]["id"])
    with pytest.raises(RuleError):
        make_session(store, premises_id=site["id"])
    with pytest.raises(RuleError):
        digital.schedule_session(
            store,
            ACTOR,
            title="Other",
            starts_at="2027-01-10T11:00+00:00",
            ends_at="2027-01-10T13:00+00:00",
            lead_staff_id=clinic["attorney"]["id"],
        )


def test_booking_capacity_and_duplicates(store):
    session = make_session(store)
    person = make_person(store)
    digital.book_attendee(
        store, ACTOR, session_id=session["id"], person_id=person["id"], skill_before=2
    )
    with pytest.raises(RuleError):
        digital.book_attendee(store, ACTOR, session_id=session["id"], person_id=person["id"])
    digital.book_attendee(store, ACTOR, session_id=session["id"], display_name="Walk-in")
    with pytest.raises(RuleError):
        digital.book_attendee(store, ACTOR, session_id=session["id"], display_name="Third")
    with pytest.raises(RuleError):
        digital.book_attendee(store, ACTOR, session_id=session["id"])


def test_attendance_device_loan_and_report(store):
    session = make_session(store)
    a = digital.book_attendee(
        store, ACTOR, session_id=session["id"], display_name="A", skill_before=1
    )
    b = digital.book_attendee(
        store, ACTOR, session_id=session["id"], display_name="B", skill_before=3
    )
    digital.record_attendance(store, ACTOR, a["id"], skill_after=4, device_id="TAB-1")
    with pytest.raises(RuleError):
        digital.record_attendance(store, ACTOR, b["id"], device_id="TAB-1")
    digital.record_attendance(store, ACTOR, b["id"], attended=False)
    with pytest.raises(StateError):
        digital.transition_session(store, ACTOR, session["id"], "cancelled", reason="x")
    digital.return_device(store, ACTOR, a["id"], on=date.today().isoformat())
    with pytest.raises(StateError):
        digital.return_device(store, ACTOR, a["id"])
    digital.transition_session(store, ACTOR, session["id"], "held")
    report = digital.digital_report(store)
    assert report["sessions_held"] == 1 and report["attended"] == 1
    assert report["attendance_rate_pct"] == 50.0
    assert report["mean_skill_gain"] == 3.0
    assert report["devices_out"] == []
    assert digital.list_sessions(store)[0]["attended_count"] == 1
