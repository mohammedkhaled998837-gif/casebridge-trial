"""Appointment reminder scheduling, attempts and report."""

import pytest

from casebridge import reminders, scheduling
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _appointment(clinic):
    store = clinic["store"]
    person, _intake, matter = make_matter(clinic)
    return scheduling.book_appointment(
        store,
        ACTOR,
        person_id=person["id"],
        staff_id=clinic["attorney"]["id"],
        starts_at="2026-01-12T10:00+00:00",
        ends_at="2026-01-12T11:00+00:00",
        purpose="review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )


def test_reminder_lifecycle_and_privacy(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    appointment = _appointment(clinic)
    with pytest.raises(ValidationError):  # after appointment day
        reminders.add_reminder(
            store,
            ACTOR,
            appointment_id=appointment["id"],
            scheduled_on="2026-01-13",
            channel="sms",
            language="en",
            consent_basis="explicit",
            contact_detail="secret number",
        )
    reminder = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on="2026-01-10",
        channel="sms",
        language="en",
        consent_basis="explicit",
        contact_detail="secret number",
        message_detail="secret message",
    )
    assert reminder["person_id"] == appointment["person_id"]
    with pytest.raises(RuleError):  # duplicate channel/day
        reminders.add_reminder(
            store,
            ACTOR,
            appointment_id=appointment["id"],
            scheduled_on="2026-01-10",
            channel="sms",
            language="en",
            consent_basis="explicit",
            contact_detail="secret number",
        )
    with pytest.raises(StateError):  # confirm before sent
        reminders.confirm_reminder(store, ACTOR, reminder["id"])
    with pytest.raises(ValidationError):  # attempt before scheduled day
        reminders.record_attempt(
            store,
            ACTOR,
            reminder["id"],
            attempted_by_staff_id=staff,
            outcome="no_answer",
            attempted_on="2026-01-09",
            max_attempts=3,
        )
    attempt = reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="no_answer",
        attempted_on="2026-01-10",
        detail="secret detail",
        max_attempts=3,
    )
    assert attempt["reminder_status"] == "scheduled" and attempt["attempts"] == 1
    delivered = reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="delivered",
        attempted_on="2026-01-10",
        max_attempts=3,
    )
    assert delivered["reminder_status"] == "sent"
    with pytest.raises(ValidationError):  # confirm before sent_on
        reminders.confirm_reminder(store, ACTOR, reminder["id"], confirmed_on="2026-01-09")
    confirmed = reminders.confirm_reminder(store, ACTOR, reminder["id"], confirmed_on="2026-01-11")
    assert confirmed["status"] == "confirmed"
    listed = reminders.list_reminders(store, status="confirmed")
    assert listed[0]["attempts"] == 2
    assert "secret" not in str(listed)
    assert "secret" not in str(reminders.list_attempts(store, reminder_id=reminder["id"]))


def test_reminder_failure_cancel_and_report(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    appointment = _appointment(clinic)
    failing = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on="2026-01-08",
        channel="email",
        language="en",
        consent_basis="explicit",
        contact_detail="client@example.org",
    )
    for day in ("2026-01-08", "2026-01-09"):
        result = reminders.record_attempt(
            store,
            ACTOR,
            failing["id"],
            attempted_by_staff_id=staff,
            outcome="failed",
            attempted_on=day,
            max_attempts=3,
        )
        assert result["reminder_status"] == "scheduled"
    result = reminders.record_attempt(
        store,
        ACTOR,
        failing["id"],
        attempted_by_staff_id=staff,
        outcome="no_answer",
        attempted_on="2026-01-10",
        max_attempts=3,
    )
    assert result["reminder_status"] == "failed" and result["attempts"] == 3
    with pytest.raises(StateError):
        reminders.cancel_reminder(store, ACTOR, failing["id"], note="too late")
    overdue = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on="2026-01-09",
        channel="letter",
        language="en",
        consent_basis="explicit",
        contact_detail="1 Clinic Street",
    )
    report = reminders.reminders_report(store, as_of="2026-01-10")
    assert report["totals"]["failed"] == 1 and report["totals"]["overdue"] == 1
    assert [e["id"] for e in report["overdue"]] == [overdue["id"]]
    assert report["by_channel"]["email"]["delivery_rate"] == 0.0
    cancelled = reminders.cancel_reminder(store, ACTOR, overdue["id"], note="client moved")
    assert cancelled["status"] == "cancelled"
    with pytest.raises(ValidationError):
        reminders.list_reminders(store, channel="pigeon")
