"""Reader defect (money-seven case 3): a PAT test that already
happened cannot be dated tomorrow.

Hand check: a kettle last tested 2026-09-01 on a 90-day interval
was due 2026-11-30 and is overdue. Registering an appliance with a
future last_tested_on, or recording a passing test 17 days after
today, must be refused by field name with nothing recorded, so the
overdue kettle stays overdue. A real test today then returns it to
service with next due today + 90 days.
"""

from datetime import date, timedelta

import pytest

from casebridge import pat_testing
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_pat_test_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]

    with pytest.raises(ValidationError, match="last_tested_on cannot be in the future"):
        pat_testing.add_appliance(
            store, ACTOR, code="FUT-1", kind="kettle", test_interval_days=90, last_tested_on=FUTURE
        )
    assert pat_testing.list_appliances(store) == []

    item = pat_testing.add_appliance(
        store,
        ACTOR,
        code="KET-9",
        kind="kettle",
        test_interval_days=90,
        last_tested_on="2026-09-01",
    )
    assert item["next_due_on"] == "2026-11-30" and item["overdue"] is True

    with pytest.raises(ValidationError, match="tested_on cannot be in the future"):
        pat_testing.record_test(
            store, ACTOR, item["id"], tested_by_staff_id=staff, outcome="pass", tested_on=FUTURE
        )
    detail = pat_testing.list_appliances(store)[0]
    assert detail["overdue"] is True and detail["last_tested_on"] == "2026-09-01"
    assert pat_testing.list_tests(store, appliance_id=item["id"]) == []

    passed = pat_testing.record_test(
        store,
        ACTOR,
        item["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on=date.today().isoformat(),
    )
    assert passed["appliance_status"] == "in_service"
    detail = pat_testing.list_appliances(store)[0]
    expected_due = (date.today() + timedelta(days=90)).isoformat()
    assert detail["next_due_on"] == expected_due and detail["overdue"] is False
