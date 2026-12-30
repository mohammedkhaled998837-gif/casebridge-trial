"""A device return dated in the future has not happened yet.

Hand calculation: one attendee borrows TAB-1, so exactly one device
is out. A return dated 17 days ahead must be refused by field name
and the device must still be out (1). Returning it today then
brings devices out to exactly 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import digital
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_device_return_is_refused_by_name(store):
    today = date.today()
    session = digital.schedule_session(
        store,
        ACTOR,
        title="Email basics",
        starts_at=f"{today.isoformat()}T10:00+00:00",
        ends_at=f"{today.isoformat()}T12:00+00:00",
        topic="email",
        capacity=2,
    )
    attendee = digital.book_attendee(
        store, ACTOR, session_id=session["id"], display_name="A", skill_before=1
    )
    digital.record_attendance(store, ACTOR, attendee["id"], skill_after=4, device_id="TAB-1")
    assert len(digital.digital_report(store)["devices_out"]) == 1

    future = (today + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        digital.return_device(store, ACTOR, attendee["id"], on=future)
    assert len(digital.digital_report(store)["devices_out"]) == 1

    returned = digital.return_device(store, ACTOR, attendee["id"], on=today.isoformat())
    assert returned["device_returned_on"] == today.isoformat()
    assert digital.digital_report(store)["devices_out"] == []
