"""Reader defect (money-seven case 3): a pest visit that already
happened cannot be dated tomorrow.

Hand check: a contract last visited 2026-10-01 on a 42-day interval
was due 2026-11-12 and is overdue. Registering a contract with a
future last_visit_on, or recording a visit 17 days after today,
must be refused by field name with nothing recorded, so the overdue
contract stays overdue. A real visit today then clears it with next
due today + 42 days.
"""

from datetime import date, timedelta

import pytest

from casebridge import pest_control
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_pest_visit_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]

    with pytest.raises(ValidationError, match="last_visit_on cannot be in the future"):
        pest_control.add_contract(
            store, ACTOR, code="FUT-1", visit_interval_days=42, last_visit_on=FUTURE
        )
    assert pest_control.list_contracts(store) == []

    contract = pest_control.add_contract(
        store, ACTOR, code="PEST-9", visit_interval_days=42, last_visit_on="2026-10-01"
    )
    assert contract["next_visit_due_on"] == "2026-11-12"
    assert contract["visit_overdue"] is True

    with pytest.raises(ValidationError, match="visited_on cannot be in the future"):
        pest_control.record_visit(
            store,
            ACTOR,
            contract["id"],
            visited_by_staff_id=staff,
            activity_found="none",
            visited_on=FUTURE,
        )
    detail = pest_control.list_contracts(store)[0]
    assert detail["visit_overdue"] is True
    assert detail["last_visit_on"] == "2026-10-01"
    assert pest_control.list_visits(store, contract_id=contract["id"]) == []

    visited = pest_control.record_visit(
        store,
        ACTOR,
        contract["id"],
        visited_by_staff_id=staff,
        activity_found="none",
        visited_on=date.today().isoformat(),
    )
    assert visited["visit_overdue"] is False
    assert visited["next_visit_due_on"] == (date.today() + timedelta(days=42)).isoformat()
    assert visited["visits"] == 1
