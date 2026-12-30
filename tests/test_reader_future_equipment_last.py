"""A last-service date at registration already happened, so a future
one is refused by name instead of hiding the overdue service today.
"""

from datetime import date, timedelta

import pytest

from casebridge import intruder_alarms
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_last_service_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="last_service_on"):
        intruder_alarms.add_alarm(
            store, ACTOR, code="ALM-F", zones=8, service_interval_days=90, last_service_on=future
        )
    assert intruder_alarms.list_alarms(store) == []
    # By hand: serviced today, +90 days = due today + 90; not overdue,
    # and a real test today is accepted after the refused future date.
    alarm = intruder_alarms.add_alarm(
        store,
        ACTOR,
        code="ALM-F",
        zones=8,
        service_interval_days=90,
        last_service_on=date.today().isoformat(),
    )
    assert alarm["next_service_due_on"] == (date.today() + timedelta(days=90)).isoformat()
    assert alarm["service_overdue"] is False
    done = intruder_alarms.record_test(
        store,
        ACTOR,
        alarm["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on=date.today().isoformat(),
        zones_tested=8,
    )
    assert done["service_overdue"] is False
