"""Reminder attempt limit is the clinic's choice, never invented."""

import inspect

import pytest
from conftest import ACTOR, make_matter

from casebridge import reminders, scheduling


def test_max_attempts_has_no_invented_default():
    param = inspect.signature(reminders.record_attempt).parameters["max_attempts"]
    assert param.default is inspect.Parameter.empty
    assert not hasattr(reminders, "MAX_ATTEMPTS")


def test_clinic_limit_two_fails_reminder_on_second_attempt(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    person, _intake, matter = make_matter(clinic)
    appointment = scheduling.book_appointment(
        store,
        ACTOR,
        person_id=person["id"],
        staff_id=staff,
        starts_at="2026-02-12T10:00+00:00",
        ends_at="2026-02-12T11:00+00:00",
        purpose="review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )
    reminder = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on="2026-02-10",
        channel="sms",
        language="en",
        consent_basis="explicit",
        contact_detail="x",
    )
    first = reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="no_answer",
        attempted_on="2026-02-10",
        max_attempts=2,
    )
    assert first["reminder_status"] == "scheduled"
    second = reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="no_answer",
        attempted_on="2026-02-11",
        max_attempts=2,
    )
    assert second["reminder_status"] == "failed" and second["attempts"] == 2
    with pytest.raises(TypeError):
        reminders.record_attempt(
            store,
            ACTOR,
            reminder["id"],
            attempted_by_staff_id=staff,
            outcome="no_answer",
            attempted_on="2026-02-11",
        )
