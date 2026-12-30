"""Future-dated access-equipment inspections are refused by name.

Hand calculation: a ladder last inspected 100 days ago on a
90-day interval was due 10 days ago, so it is overdue today.
An inspection dated 17 days ahead must not clear that overdue
state today, and registering equipment with a future last
inspection must not create it. The same inspection today
records once: next due is today + 90 days, overdue clears.
"""

from datetime import date, timedelta

import pytest

from casebridge import access_equipment
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_inspection_dates_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    ladder = access_equipment.add_equipment(
        store,
        ACTOR,
        code="LAD-9",
        inspection_interval_days=90,
        last_inspected_on=(today - timedelta(days=100)).isoformat(),
    )
    assert ladder["inspection_overdue"] is True
    assert ladder["next_inspection_due_on"] == (today - timedelta(days=10)).isoformat()

    with pytest.raises(ValidationError, match="inspected_on cannot be in the future"):
        access_equipment.record_inspection(
            store,
            ACTOR,
            ladder["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on=future,
        )
    with pytest.raises(ValidationError, match="last_inspected_on cannot be in the future"):
        access_equipment.add_equipment(store, ACTOR, code="TWR-9", last_inspected_on=future)

    rows = access_equipment.list_equipment(store)
    assert [row["code"] for row in rows] == ["LAD-9"]
    assert rows[0]["inspection_overdue"] is True
    assert rows[0]["inspections"] == 0
    assert access_equipment.access_report(store)["totals"]["inspection_overdue"] == 1

    passed = access_equipment.record_inspection(
        store,
        ACTOR,
        ladder["id"],
        inspected_by_staff_id=staff,
        outcome="pass",
        inspected_on=today.isoformat(),
    )
    assert passed["equipment_status"] == "in_service"
    row = access_equipment.list_equipment(store)[0]
    assert row["last_inspected_on"] == today.isoformat()
    assert row["next_inspection_due_on"] == (today + timedelta(days=90)).isoformat()
    assert row["inspection_overdue"] is False
    assert row["inspections"] == 1
