"""Future-dated asbestos steps are refused by name (money-seven case 3).

Hand calculation: a material last inspected 2026-09-01 on a 90-day
interval was due 2026-11-30 and is overdue. An inspection, a
registration last-inspection date, or a removal dated 17 days ahead
has not happened: each is refused naming its field and nothing is
recorded, so the material stays overdue. Inspecting it today puts
the next due date at today + 90 days.
"""

from datetime import date, timedelta

import pytest

from casebridge import asbestos
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_asbestos_steps_refused_by_name(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()

    with pytest.raises(ValidationError, match="last_inspected_on cannot be in the future"):
        asbestos.add_material(
            store, ACTOR, code="ASB-F1", inspection_interval_days=90, last_inspected_on=future
        )
    assert asbestos.list_materials(store) == []

    material = asbestos.add_material(
        store, ACTOR, code="ASB-1", inspection_interval_days=90, last_inspected_on="2026-09-01"
    )
    assert material["next_inspection_due_on"] == "2026-11-30"
    assert material["inspection_overdue"] is True

    with pytest.raises(ValidationError, match="inspected_on cannot be in the future"):
        asbestos.record_inspection(
            store,
            ACTOR,
            material["id"],
            inspected_by_staff_id=attorney,
            condition_found="good",
            inspected_on=future,
        )
    with pytest.raises(ValidationError, match="removed_on cannot be in the future"):
        asbestos.remove_material(
            store, ACTOR, material["id"], removal_detail="Licensed contractor", removed_on=future
        )
    detail = asbestos.list_materials(store)[0]
    assert detail["inspection_overdue"] is True
    assert detail["inspections"] == 0
    assert detail["status"] == "in_situ"

    asbestos.record_inspection(
        store,
        ACTOR,
        material["id"],
        inspected_by_staff_id=attorney,
        condition_found="good",
        inspected_on=today.isoformat(),
    )
    detail = asbestos.list_materials(store)[0]
    assert detail["next_inspection_due_on"] == (today + timedelta(days=90)).isoformat()
    assert detail["inspection_overdue"] is False
    assert detail["inspections"] == 1
