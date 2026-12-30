"""COSHH chemicals: stock, expiry, control assessments."""

import pytest

from casebridge import coshh
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_missing_controls_quarantine_until_remedied(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    chemical = coshh.add_chemical(store, ACTOR, code="ch-1", hazard_class="corrosive", containers=4)
    assert chemical["code"] == "CH-1"
    with pytest.raises(ValidationError):
        coshh.record_assessment(
            store,
            ACTOR,
            chemical["id"],
            assessed_by_staff_id=attorney,
            controls_in_place=False,
            assessed_on="2026-01-05",
        )
    result = coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=False,
        assessed_on="2026-01-05",
        action_detail="Fit locked cabinet",
    )
    assert result["outcome"] == "action_required"
    assert result["chemical_status"] == "quarantined"
    with pytest.raises(StateError):
        coshh.move_stock(
            store,
            ACTOR,
            chemical["id"],
            moved_by_staff_id=attorney,
            delta_containers=-1,
            reason="Cleaning",
        )
    fixed = coshh.record_assessment(
        store,
        ACTOR,
        chemical["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=True,
        assessed_on="2026-02-01",
    )
    assert fixed["chemical_status"] == "in_use"


def test_stock_never_negative_and_moves_recorded(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    chemical = coshh.add_chemical(store, ACTOR, code="CH-2", containers=2)
    with pytest.raises(RuleError):
        coshh.move_stock(
            store,
            ACTOR,
            chemical["id"],
            moved_by_staff_id=attorney,
            delta_containers=-3,
            reason="Cleaning",
        )
    with pytest.raises(ValidationError):
        coshh.move_stock(
            store,
            ACTOR,
            chemical["id"],
            moved_by_staff_id=attorney,
            delta_containers=0,
            reason="Nothing",
        )
    moved = coshh.move_stock(
        store,
        ACTOR,
        chemical["id"],
        moved_by_staff_id=attorney,
        delta_containers=6,
        moved_on="2026-01-10",
        reason="Delivery",
    )
    assert moved["containers"] == 8
    moves = coshh.list_stock_moves(store, chemical_id=chemical["id"])
    assert [m["delta_containers"] for m in moves] == [6]


def test_expired_stock_cannot_be_used_or_passed(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    chemical = coshh.add_chemical(store, ACTOR, code="CH-3", containers=3, expires_on="2026-01-31")
    with pytest.raises(StateError):
        coshh.move_stock(
            store,
            ACTOR,
            chemical["id"],
            moved_by_staff_id=attorney,
            delta_containers=-1,
            moved_on="2026-02-01",
            reason="Cleaning",
        )
    with pytest.raises(ValidationError):
        coshh.record_assessment(
            store,
            ACTOR,
            chemical["id"],
            assessed_by_staff_id=attorney,
            controls_in_place=True,
            assessed_on="2026-02-01",
        )
    detail = coshh.list_chemicals(store, as_of="2026-02-01")[0]
    assert detail["expired"] is True


def test_disposal_zeroes_stock_and_blocks_use(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    chemical = coshh.add_chemical(store, ACTOR, code="CH-4", containers=5)
    disposed = coshh.dispose_chemical(
        store, ACTOR, chemical["id"], disposal_detail="Licensed waste", disposed_on="2026-03-01"
    )
    assert disposed["status"] == "disposed"
    assert disposed["containers"] == 0
    with pytest.raises(StateError):
        coshh.dispose_chemical(store, ACTOR, chemical["id"], disposal_detail="Again")
    with pytest.raises(StateError):
        coshh.record_assessment(
            store, ACTOR, chemical["id"], assessed_by_staff_id=attorney, controls_in_place=True
        )


def test_report_quarantined_expired_overdue(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    old = coshh.add_chemical(
        store,
        ACTOR,
        code="CH-5",
        containers=1,
        expires_on="2026-01-01",
        storage_detail="Under sink",
    )
    coshh.record_assessment(
        store,
        ACTOR,
        old["id"],
        assessed_by_staff_id=attorney,
        controls_in_place=False,
        assessed_on="2025-05-01",
        action_detail="Dispose",
    )
    coshh.add_chemical(store, ACTOR, code="CH-6", hazard_class="flammable")
    report = coshh.coshh_report(store, as_of="2026-06-01")
    assert [e["code"] for e in report["quarantined"]] == ["CH-5"]
    assert [e["code"] for e in report["expired"]] == ["CH-5"]
    assert {e["code"] for e in report["assessment_overdue"]} == {"CH-5", "CH-6"}
    assert [e["code"] for e in report["out_of_stock"]] == ["CH-6"]
    assert "Under sink" not in str(report)
