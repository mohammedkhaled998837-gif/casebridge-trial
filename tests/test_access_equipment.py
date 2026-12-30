"""Access equipment: quarantine on failed inspection, derived due dates."""

import pytest

from casebridge import access_equipment
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_failed_inspection_quarantines_until_remedied_pass(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    ladder = access_equipment.add_equipment(
        store, ACTOR, code="lad-1", kind="ladder", location_detail="secret store"
    )
    assert ladder["inspection_overdue"] is True
    with pytest.raises(RuleError):
        access_equipment.add_equipment(store, ACTOR, code="LAD-1")
    with pytest.raises(ValidationError):  # fail must name defect
        access_equipment.record_inspection(
            store,
            ACTOR,
            ladder["id"],
            inspected_by_staff_id=staff,
            outcome="fail",
            inspected_on="2026-01-05",
        )
    failed = access_equipment.record_inspection(
        store,
        ACTOR,
        ladder["id"],
        inspected_by_staff_id=staff,
        outcome="fail",
        inspected_on="2026-01-05",
        defect_detail="cracked rung",
    )
    assert failed["equipment_status"] == "quarantined"
    with pytest.raises(ValidationError):  # pass with unremedied defect
        access_equipment.record_inspection(
            store,
            ACTOR,
            ladder["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2026-01-06",
            defect_detail="cracked rung",
        )
    passed = access_equipment.record_inspection(
        store,
        ACTOR,
        ladder["id"],
        inspected_by_staff_id=staff,
        outcome="pass",
        inspected_on="2026-01-06",
        defect_detail="rung replaced",
        remedied=True,
    )
    assert passed["equipment_status"] == "in_service"
    detail = access_equipment.list_equipment(store, as_of="2026-02-01")[0]
    assert detail["next_inspection_due_on"] == "2026-04-06"
    assert detail["inspections"] == 2
    report = access_equipment.access_report(store, as_of="2026-05-01")
    assert report["totals"]["inspection_overdue"] == 1
    assert report["in_service_by_kind"] == {"ladder": 1}
    assert "secret store" not in str(report)


def test_retire_and_validation(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    tower = access_equipment.add_equipment(
        store, ACTOR, code="TWR-1", kind="tower", last_inspected_on="2026-01-01"
    )
    with pytest.raises(ValidationError):  # before last inspection
        access_equipment.record_inspection(
            store,
            ACTOR,
            tower["id"],
            inspected_by_staff_id=staff,
            outcome="pass",
            inspected_on="2025-12-01",
        )
    inspections = access_equipment.list_inspections(store, equipment_id=tower["id"])
    assert inspections == []
    retired = access_equipment.retire_equipment(store, ACTOR, tower["id"], note="scrapped")
    assert retired["status"] == "retired" and retired["inspection_overdue"] is False
    with pytest.raises(StateError):
        access_equipment.record_inspection(
            store, ACTOR, tower["id"], inspected_by_staff_id=staff, outcome="pass"
        )
    with pytest.raises(ValidationError):
        access_equipment.list_equipment(store, kind="crane")
