import pytest
from conftest import ACTOR, CHOICES, make_matter, make_person

from casebridge import scheduling, sessions
from casebridge.errors import ConflictError, RuleError, StateError

START = "2026-02-02T09:00:00+00:00"
END = "2026-02-02T12:00:00+00:00"


def make_session(clinic, capacity=2, **kwargs):
    kwargs.setdefault("max_session_hours", 8)
    kwargs.setdefault("ends_at", END)
    return sessions.create_session(
        clinic["store"],
        ACTOR,
        title="Housing clinic",
        starts_at=START,
        capacity=capacity,
        issue_area="housing",
        lead_staff_id=clinic["attorney"]["id"],
        **kwargs,
    )


def test_session_booking_waitlist_and_promotion(clinic):
    store = clinic["store"]
    session = make_session(clinic, capacity=1)
    first = make_person(store, name="First Person")
    second = make_person(store, name="Second Person")
    b1 = sessions.book_session(
        store, ACTOR, session["id"], person_id=first["id"], booked_on="2026-01-20"
    )
    b2 = sessions.book_session(
        store, ACTOR, session["id"], person_id=second["id"], booked_on="2026-01-20"
    )
    assert b1["status"] == "booked"
    assert (b2["status"], b2["waitlist_position"]) == ("waitlisted", 1)
    with pytest.raises(RuleError):
        sessions.book_session(
            store, ACTOR, session["id"], person_id=first["id"], booked_on="2026-01-20"
        )
    resolved = sessions.resolve_booking(store, ACTOR, b1["id"], outcome="cancelled")
    assert resolved["promoted_booking_id"] == b2["id"]
    detail = sessions.get_session(store, session["id"])
    assert detail["booked_count"] == 1
    assert detail["waitlisted_count"] == 0


def test_interpreter_needed_flag_and_assignment(clinic):
    store = clinic["store"]
    session = make_session(clinic)  # lead speaks en,es
    person = make_person(store, name="Ana Lima", language="pt")
    booking = sessions.book_session(
        store, ACTOR, session["id"], person_id=person["id"], booked_on="2026-01-20"
    )
    assert booking["interpreter_needed"] is True
    assert sessions.get_session(store, session["id"])["languages_needed"] == ["pt"]
    sessions.assign_interpreter(
        store, ACTOR, session["id"], interpreter_id=clinic["interpreter"]["id"], language="pt"
    )
    detail = sessions.get_session(store, session["id"])
    assert detail["languages_needed"] == []
    assert detail["bookings"][0]["interpreter_needed"] is False
    with pytest.raises(RuleError):
        sessions.assign_interpreter(
            store, ACTOR, session["id"], interpreter_id=clinic["interpreter"]["id"], language="fr"
        )


def test_staff_and_interpreter_double_booking_refused(clinic):
    store = clinic["store"]
    make_session(clinic)
    with pytest.raises(ConflictError):
        sessions.create_session(
            store,
            ACTOR,
            title="Overlap",
            starts_at="2026-02-02T11:00:00+00:00",
            ends_at="2026-02-02T13:00:00+00:00",
            capacity=5,
            max_session_hours=8,
            lead_staff_id=clinic["attorney"]["id"],
        )
    # Interpreter assigned to the session cannot take an overlapping appointment.
    session = sessions.list_sessions(store)[0]
    sessions.assign_interpreter(
        store, ACTOR, session["id"], interpreter_id=clinic["interpreter"]["id"], language="pt"
    )
    person, intake, _matter = make_matter(clinic, name="Overlap Client", language="pt")
    with pytest.raises(ConflictError):
        scheduling.book_appointment(
            store,
            ACTOR,
            person_id=person["id"],
            staff_id=clinic["supervisor"]["id"],
            starts_at="2026-02-02T10:00:00+00:00",
            ends_at="2026-02-02T10:30:00+00:00",
            purpose="Advice",
            max_appointment_hours=4,
            intake_id=intake["id"],
            interpreter_id=clinic["interpreter"]["id"],
        )


def test_issue_mismatch_and_matter_match(clinic):
    store = clinic["store"]
    session = make_session(clinic)
    person, _intake, matter = make_matter(clinic, issue="benefits")
    with pytest.raises(RuleError):
        sessions.book_session(
            store,
            ACTOR,
            session["id"],
            person_id=person["id"],
            booked_on="2026-01-20",
            matter_id=matter["id"],
        )


def test_complete_requires_attendance_then_reports(clinic):
    store = clinic["store"]
    session = make_session(clinic, capacity=1)
    first = make_person(store, name="Attends Person")
    second = make_person(store, name="Waits Person")
    b1 = sessions.book_session(
        store, ACTOR, session["id"], person_id=first["id"], booked_on="2026-01-20"
    )
    sessions.book_session(
        store, ACTOR, session["id"], person_id=second["id"], booked_on="2026-01-20"
    )
    with pytest.raises(RuleError):
        sessions.complete_session(store, ACTOR, session["id"])
    sessions.resolve_booking(store, ACTOR, b1["id"], outcome="attended")
    done = sessions.complete_session(store, ACTOR, session["id"])
    assert done["status"] == "completed"
    assert done["waitlisted_count"] == 0
    report = sessions.session_report(store)
    assert report[0]["attended"] == 1
    assert report[0]["utilisation_percent"] == 100.0
    with pytest.raises(StateError):
        sessions.book_session(
            store, ACTOR, session["id"], person_id=second["id"], booked_on="2026-01-21"
        )


def test_cancel_session_cancels_bookings(clinic):
    store = clinic["store"]
    session = make_session(clinic)
    person = make_person(store)
    sessions.book_session(
        store, ACTOR, session["id"], person_id=person["id"], booked_on="2026-01-20"
    )
    cancelled = sessions.cancel_session(store, ACTOR, session["id"], reason="venue closed")
    assert cancelled["status"] == "cancelled"
    assert cancelled["bookings"][0]["status"] == "cancelled"
    assert "venue closed" in cancelled["bookings"][0]["outcome_note"]


def test_resize_promotes_and_refuses_shrink_below_booked(clinic):
    store = clinic["store"]
    session = make_session(clinic, capacity=1)
    first = make_person(store, name="First Person")
    second = make_person(store, name="Second Person", language="pt")
    sessions.book_session(
        store, ACTOR, session["id"], person_id=first["id"], booked_on="2026-01-20"
    )
    b2 = sessions.book_session(
        store, ACTOR, session["id"], person_id=second["id"], booked_on="2026-01-20"
    )
    assert b2["status"] == "waitlisted"
    needs = sessions.interpreter_needs(store)
    assert needs[0]["languages_needed"] == ["pt"]
    grown = sessions.resize_session(store, ACTOR, session["id"], capacity=2)
    assert grown["promoted_booking_ids"] == [b2["id"]]
    assert grown["booked_count"] == 2
    with pytest.raises(RuleError):
        sessions.resize_session(store, ACTOR, session["id"], capacity=1)


def test_book_waitlist_entry_into_session(clinic):
    from casebridge import intakes, waitlist

    store = clinic["store"]
    person = make_person(store, name="Waiting Client")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs clinic",
        received_on="2026-01-05",
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-06",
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
    session = make_session(clinic)
    booking = sessions.book_waitlist_entry(
        store, ACTOR, session["id"], entry_id=entry["id"], booked_on="2026-01-20"
    )
    assert booking["status"] == "booked"
    assert booking["intake_id"] == intake["id"]
    assert booking["waitlist_entry_id"] == entry["id"]
    # Entry remains on the triage waitlist.
    assert (
        waitlist.list_waitlist(
            store,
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
        )[0]["status"]
        == "waiting"
    )


def test_waitlist_renumber_does_not_bump_updated_at(clinic):
    store = clinic["store"]
    session = make_session(clinic, capacity=1)
    bookings = [
        sessions.book_session(
            store,
            ACTOR,
            session["id"],
            person_id=make_person(store, name=f"Person {n}")["id"],
            booked_on="2026-01-20",
        )
        for n in range(3)
    ]
    sentinel = "2000-01-01T00:00:00+00:00"
    with store.write() as conn:
        conn.execute(
            "UPDATE session_bookings SET updated_at = ? WHERE id = ?", (sentinel, bookings[2]["id"])
        )
    sessions.resolve_booking(store, ACTOR, bookings[0]["id"], outcome="cancelled")
    with store.write() as conn:
        row = conn.execute(
            "SELECT waitlist_position, updated_at FROM session_bookings WHERE id = ?",
            (bookings[2]["id"],),
        ).fetchone()
    assert row["waitlist_position"] == 1
    assert row["updated_at"] == sentinel


def test_session_max_hours_is_clinic_choice(clinic):
    store = clinic["store"]
    # Five-hour session judged only by the clinic's stated maximum.
    with pytest.raises(Exception, match="max_session_hours"):
        sessions.create_session(
            store,
            ACTOR,
            title="No limit stated",
            starts_at=START,
            ends_at="2026-02-02T14:00:00+00:00",
            capacity=5,
        )
    with pytest.raises(Exception, match="at most 4 hours"):
        make_session(clinic, ends_at="2026-02-02T14:00:00+00:00", max_session_hours=4)
    created = make_session(clinic, ends_at="2026-02-02T14:00:00+00:00", max_session_hours=5)
    assert created["status"] == "scheduled"
    for bad in (0, -1, True, "8"):
        with pytest.raises(Exception, match="max_session_hours"):
            make_session(clinic, max_session_hours=bad)
