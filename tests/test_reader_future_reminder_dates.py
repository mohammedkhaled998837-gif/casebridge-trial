"""Future-dated reminder attempts and confirmations are refused by name.

Hand calculation: one appointment 30 days ahead, one reminder
scheduled today and one planned 17 days ahead. An attempt dated
17 days ahead must record nothing: both reminders stay scheduled
with 0 attempts and the report totals stay reminders=2,
scheduled=2, sent=0, confirmed=0, overdue=0.
The same attempt today records once (attempts=1, status sent), a
confirmation dated 17 days ahead records nothing (still sent, no
confirmed_on), and confirming today closes it confirmed with
sent_on and confirmed_on both today. Scheduling a reminder ahead
stays a legitimate plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import reminders, scheduling
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter


def test_future_attempt_and_confirmation_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    person, _intake, matter = make_matter(clinic)
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    appointment_day = today + timedelta(days=30)
    appointment = scheduling.book_appointment(
        store,
        ACTOR,
        person_id=person["id"],
        staff_id=staff,
        starts_at=f"{appointment_day.isoformat()}T10:00+00:00",
        ends_at=f"{appointment_day.isoformat()}T11:00+00:00",
        purpose="review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )
    reminder = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on=today.isoformat(),
        channel="sms",
        language="en",
        consent_basis="explicit",
        contact_detail="secret number",
    )
    # A reminder scheduled ahead is still a legitimate plan.
    planned = reminders.add_reminder(
        store,
        ACTOR,
        appointment_id=appointment["id"],
        scheduled_on=future,
        channel="email",
        language="en",
        consent_basis="explicit",
        contact_detail="client@example.org",
    )
    assert planned["status"] == "scheduled"

    with pytest.raises(ValidationError, match="attempted_on cannot be in the future"):
        reminders.record_attempt(
            store,
            ACTOR,
            reminder["id"],
            attempted_by_staff_id=staff,
            outcome="delivered",
            attempted_on=future,
            max_attempts=3,
        )
    listed = reminders.list_reminders(store, status="scheduled")
    assert len(listed) == 2
    assert all(entry["attempts"] == 0 and entry["sent_on"] is None for entry in listed)
    totals = reminders.reminders_report(store)["totals"]
    assert totals == {
        "reminders": 2,
        "scheduled": 2,
        "sent": 0,
        "confirmed": 0,
        "failed": 0,
        "overdue": 0,
    }

    attempt = reminders.record_attempt(
        store,
        ACTOR,
        reminder["id"],
        attempted_by_staff_id=staff,
        outcome="delivered",
        attempted_on=today.isoformat(),
        max_attempts=3,
    )
    assert attempt["reminder_status"] == "sent" and attempt["attempts"] == 1

    with pytest.raises(ValidationError, match="confirmed_on cannot be in the future"):
        reminders.confirm_reminder(store, ACTOR, reminder["id"], confirmed_on=future)
    sent = reminders.list_reminders(store, status="sent")
    assert len(sent) == 1
    assert sent[0]["sent_on"] == today.isoformat() and sent[0]["confirmed_on"] is None

    confirmed = reminders.confirm_reminder(
        store, ACTOR, reminder["id"], confirmed_on=today.isoformat()
    )
    assert confirmed["status"] == "confirmed"
    assert confirmed["sent_on"] == today.isoformat()
    assert confirmed["confirmed_on"] == today.isoformat()
