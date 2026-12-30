"""Asbestos register: condition inspections, action, removal."""

import pytest

from casebridge import asbestos
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_damaged_material_starts_action_required(clinic):
    store = clinic["store"]
    material = asbestos.add_material(
        store, ACTOR, code="asb-1", kind="pipe_lagging", condition="damaged"
    )
    assert material["code"] == "ASB-1"
    assert material["status"] == "action_required"
    assert material["inspection_overdue"] is True
    with pytest.raises(RuleError):
        asbestos.add_material(store, ACTOR, code="ASB-1")


def test_unsound_inspection_must_require_named_action(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    material = asbestos.add_material(store, ACTOR, code="ASB-2")
    with pytest.raises(ValidationError):
        asbestos.record_inspection(
            store,
            ACTOR,
            material["id"],
            inspected_by_staff_id=attorney,
            condition_found="poor",
            inspected_on="2026-01-05",
        )
    with pytest.raises(ValidationError):
        asbestos.record_inspection(
            store,
            ACTOR,
            material["id"],
            inspected_by_staff_id=attorney,
            condition_found="poor",
            inspected_on="2026-01-05",
            action_required=True,
        )
    result = asbestos.record_inspection(
        store,
        ACTOR,
        material["id"],
        inspected_by_staff_id=attorney,
        condition_found="poor",
        inspected_on="2026-01-05",
        action_required=True,
        action_detail="Seal and re-inspect",
    )
    assert result["material_status"] == "action_required"


def test_action_clears_only_when_remedied(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    material = asbestos.add_material(store, ACTOR, code="ASB-3", condition="poor")
    still = asbestos.record_inspection(
        store,
        ACTOR,
        material["id"],
        inspected_by_staff_id=attorney,
        condition_found="fair",
        inspected_on="2026-02-01",
    )
    assert still["material_status"] == "action_required"
    with pytest.raises(ValidationError):
        asbestos.record_inspection(
            store,
            ACTOR,
            material["id"],
            inspected_by_staff_id=attorney,
            condition_found="damaged",
            inspected_on="2026-02-02",
            action_required=True,
            action_detail="Remove",
            remedied=True,
        )
    fixed = asbestos.record_inspection(
        store,
        ACTOR,
        material["id"],
        inspected_by_staff_id=attorney,
        condition_found="good",
        inspected_on="2026-03-01",
        remedied=True,
    )
    assert fixed["material_status"] == "in_situ"
    detail = asbestos.list_materials(store, as_of="2026-03-02")[0]
    assert detail["next_inspection_due_on"] == "2027-03-01"
    assert detail["inspection_overdue"] is False


def test_encapsulation_and_removal_guards(clinic):
    store = clinic["store"]
    damaged = asbestos.add_material(store, ACTOR, code="ASB-4", condition="damaged")
    with pytest.raises(StateError):
        asbestos.encapsulate_material(store, ACTOR, damaged["id"], note="Seal it")
    sound = asbestos.add_material(store, ACTOR, code="ASB-5", condition="fair")
    sealed = asbestos.encapsulate_material(store, ACTOR, sound["id"], note="Sealed")
    assert sealed["status"] == "encapsulated"
    with pytest.raises(StateError):
        asbestos.encapsulate_material(store, ACTOR, sound["id"], note="Again")
    removed = asbestos.remove_material(
        store, ACTOR, damaged["id"], removal_detail="Licensed contractor", removed_on="2026-04-01"
    )
    assert removed["status"] == "removed"
    with pytest.raises(StateError):
        asbestos.remove_material(store, ACTOR, damaged["id"], removal_detail="Again")
    with pytest.raises(StateError):
        asbestos.record_inspection(
            store,
            ACTOR,
            damaged["id"],
            inspected_by_staff_id=clinic["attorney"]["id"],
            condition_found="good",
        )


def test_report_names_action_overdue_and_never_inspected(clinic):
    store = clinic["store"]
    asbestos.add_material(
        store,
        ACTOR,
        code="ASB-6",
        condition="damaged",
        location_detail="Boiler room",
        last_inspected_on="2025-01-01",
        inspection_interval_days=365,
    )
    asbestos.add_material(store, ACTOR, code="ASB-7", kind="roof_sheet")
    report = asbestos.asbestos_report(store, as_of="2026-06-01")
    assert [e["code"] for e in report["action_required"]] == ["ASB-6"]
    assert [e["code"] for e in report["damaged"]] == ["ASB-6"]
    assert {e["code"] for e in report["overdue"]} == {"ASB-6", "ASB-7"}
    assert [e["code"] for e in report["never_inspected"]] == ["ASB-7"]
    assert report["totals"]["materials"] == 2
    assert "Boiler room" not in str(report)


def test_inspection_cannot_predate_last(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    material = asbestos.add_material(store, ACTOR, code="ASB-8", last_inspected_on="2026-05-01")
    with pytest.raises(ValidationError):
        asbestos.record_inspection(
            store,
            ACTOR,
            material["id"],
            inspected_by_staff_id=attorney,
            condition_found="good",
            inspected_on="2026-04-01",
        )
    assert asbestos.list_inspections(store, material_id=material["id"]) == []
