"""Consumables stock derivation, counts and reorder reporting."""

import pytest

from casebridge import supplies
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _item(clinic):
    return supplies.add_item(
        clinic["store"],
        ACTOR,
        code="PAPER-A4",
        name="A4 paper",
        category="printing",
        unit="ream",
        reorder_level=5,
        target_level=20,
    )


def test_stock_movements_and_guards(clinic):
    item = _item(clinic)
    store = clinic["store"]
    supplies.record_movement(
        store,
        ACTOR,
        item_id=item["id"],
        kind="receipt",
        quantity=12,
        occurred_on="2026-12-01",
        reference="PO-1",
    )
    with pytest.raises(RuleError):
        supplies.record_movement(store, ACTOR, item_id=item["id"], kind="issue", quantity=13)
    with pytest.raises(ValidationError):
        supplies.record_movement(store, ACTOR, item_id=item["id"], kind="adjustment", quantity=-1)
    detail = supplies.record_movement(
        store,
        ACTOR,
        item_id=item["id"],
        kind="issue",
        quantity=8,
        occurred_on="2026-12-10",
        staff_id=clinic["attorney"]["id"],
    )
    assert detail["stock_on_hand"] == 4
    assert detail["below_reorder"] is True
    assert detail["suggested_order_qty"] == 16
    report = supplies.supplies_report(store, as_of="2026-12-15")
    assert report["totals"]["below_reorder"] == 1
    assert report["reorder_needed"][0]["code"] == "PAPER-A4"


def test_count_variance_resolution_adjusts_stock(clinic):
    item = _item(clinic)
    store = clinic["store"]
    supplies.record_movement(
        store, ACTOR, item_id=item["id"], kind="receipt", quantity=10, occurred_on="2026-12-01"
    )
    detail = supplies.count_item(
        store,
        ACTOR,
        item_id=item["id"],
        counted_qty=8,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-12-05",
    )
    assert detail["variance_qty"] == -2
    assert detail["stock_on_hand"] == 10
    resolved = supplies.resolve_count_variance(
        store, ACTOR, detail["count_id"], resolution_note="Two reams water-damaged", on="2026-12-06"
    )
    assert resolved["stock_on_hand"] == 8
    assert resolved["unresolved_variances"] == 0
    with pytest.raises(StateError):
        supplies.resolve_count_variance(store, ACTOR, detail["count_id"], resolution_note="Again")


def test_discontinue_requires_zero_stock(clinic):
    item = _item(clinic)
    store = clinic["store"]
    supplies.record_movement(
        store, ACTOR, item_id=item["id"], kind="receipt", quantity=3, occurred_on="2026-12-01"
    )
    with pytest.raises(RuleError):
        supplies.transition_item(
            store, ACTOR, item["id"], to_status="discontinued", note="Replaced"
        )
    supplies.record_movement(
        store,
        ACTOR,
        item_id=item["id"],
        kind="write_off",
        quantity=3,
        reason="Damaged",
        occurred_on="2026-12-02",
    )
    detail = supplies.transition_item(
        store, ACTOR, item["id"], to_status="discontinued", note="Replaced"
    )
    assert detail["status"] == "discontinued"
    assert supplies.list_items(store, category="printing")[0]["code"] == "PAPER-A4"
