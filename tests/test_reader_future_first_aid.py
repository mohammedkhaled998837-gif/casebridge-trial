"""Future-dated first-aid installation/use refused by name.

Hand check: a kit installed 40 days ago, checked pass today on a
30-day interval, is ready with next due today+30. Installing or
recording a use 17 days ahead must be refused naming the field and
record nothing; the same use today records once and flags restock.
Pad/battery expiry ahead stays a legitimate plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import first_aid
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_installed_and_use_refused(clinic):
    store = clinic["store"]
    staff = clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="installed_on cannot be in the future"):
        first_aid.add_equipment(
            store, ACTOR, code="KIT-F", kind="kit", check_interval_days=30, installed_on=future
        )
    assert first_aid.list_equipment(store) == []

    installed = (date.today() - timedelta(days=40)).isoformat()
    kit = first_aid.add_equipment(
        store, ACTOR, code="KIT-1", kind="kit", check_interval_days=30, installed_on=installed
    )
    checked = first_aid.record_check(
        store,
        ACTOR,
        kit["id"],
        checked_by_staff_id=staff,
        outcome="pass",
        checked_on=date.today().isoformat(),
    )
    assert checked["ready"] is True
    assert checked["next_check_due_on"] == (date.today() + timedelta(days=30)).isoformat()

    with pytest.raises(ValidationError, match="used_on cannot be in the future"):
        first_aid.record_use(store, ACTOR, kit["id"], reported_by_staff_id=staff, used_on=future)
    assert first_aid.list_equipment(store)[0]["ready"] is True

    used = first_aid.record_use(
        store, ACTOR, kit["id"], reported_by_staff_id=staff, used_on=date.today().isoformat()
    )
    assert used["ready"] is False
    assert used["restock_required"] in (1, True)
