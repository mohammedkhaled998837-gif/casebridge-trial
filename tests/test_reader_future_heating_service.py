"""Future-dated boiler service refused by name.

Hand calculation: last service 400 days ago on a 365-day interval
means the next service fell due 35 days ago, so the boiler is
overdue today. A service dated 17 days ahead must record nothing:
the boiler stays overdue with its original last-service date, and
a real service today then succeeds, moving the due date to today
plus 365 days and clearing the overdue flag.
"""

from datetime import date, timedelta

import pytest

from casebridge import heating
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_boiler_service_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    last = today - timedelta(days=400)
    boiler = heating.add_boiler(store, ACTOR, code="BO-1", last_service_on=last.isoformat())
    assert boiler["next_service_due_on"] == (today - timedelta(days=35)).isoformat()
    assert boiler["service_overdue"] is True
    future = (today + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="serviced_on cannot be in the future"):
        heating.record_service(store, ACTOR, boiler["id"], serviced_on=future)
    after = heating.heating_report(store)["boilers"][0]
    assert after["last_service_on"] == last.isoformat()
    assert after["service_overdue"] is True
    done = heating.record_service(store, ACTOR, boiler["id"], serviced_on=today.isoformat())
    assert done["last_service_on"] == today.isoformat()
    assert done["next_service_due_on"] == (today + timedelta(days=365)).isoformat()
    assert done["service_overdue"] is False
