"""PPE stock, issues, returns and write-offs."""

import pytest

from casebridge import ppe
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_stock_issue_return_cycle(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = ppe.add_item(
        store,
        ACTOR,
        code="glv-m",
        kind="gloves",
        size="M",
        stock_quantity=10,
        reorder_level=2,
        expiry_on="2027-01-01",
        location_detail="secret shelf",
    )
    assert item["available"] == 10 and not item["below_reorder"]
    with pytest.raises(RuleError):
        ppe.add_item(store, ACTOR, code="GLV-M")
    with pytest.raises(ValidationError):
        ppe.add_item(store, ACTOR, code="GLV-L", stock_quantity=1, reorder_level=5)
    with pytest.raises(RuleError):
        ppe.issue_item(
            store, ACTOR, item["id"], staff_id=staff, quantity=11, issued_on="2026-01-05"
        )
    issue = ppe.issue_item(
        store, ACTOR, item["id"], staff_id=staff, quantity=8, issued_on="2026-01-05"
    )
    assert issue["available_after"] == 2
    assert ppe.list_items(store, as_of="2026-01-06")[0]["below_reorder"] is True
    with pytest.raises(RuleError):
        ppe.return_item(store, ACTOR, issue["id"], quantity=9, returned_on="2026-01-06")
    returned = ppe.return_item(store, ACTOR, issue["id"], quantity=3, returned_on="2026-01-06")
    assert returned["outstanding_after"] == 5
    with pytest.raises(RuleError):  # outstanding blocks retirement
        ppe.retire_item(store, ACTOR, item["id"], note="old")
    written = ppe.write_off_issue(store, ACTOR, issue["id"], note="consumed", on="2026-01-07")
    assert written["condition"] == "consumed"
    after = ppe.list_items(store)[0]
    assert after["stock_quantity"] == 5 and after["available"] == 5  # 10 - 5 written off
    with pytest.raises(StateError):
        ppe.return_item(store, ACTOR, issue["id"], quantity=1)
    restocked = ppe.restock_item(store, ACTOR, item["id"], quantity=20)
    assert restocked["stock_quantity"] == 25
    retired = ppe.retire_item(store, ACTOR, item["id"], note="replaced")
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        ppe.issue_item(store, ACTOR, item["id"], staff_id=staff, quantity=1)


def test_expired_and_report(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    expired = ppe.add_item(
        store,
        ACTOR,
        code="MSK-1",
        kind="mask",
        stock_quantity=5,
        expiry_on="2026-01-01",
        location_detail="hidden drawer",
    )
    with pytest.raises(RuleError):
        ppe.issue_item(
            store, ACTOR, expired["id"], staff_id=staff, quantity=1, issued_on="2026-01-05"
        )
    soon = ppe.add_item(
        store,
        ACTOR,
        code="MSK-2",
        kind="mask",
        stock_quantity=5,
        reorder_level=5,
        expiry_on="2026-01-20",
    )
    ppe.issue_item(store, ACTOR, soon["id"], staff_id=staff, quantity=2, issued_on="2026-01-05")
    report = ppe.ppe_report(store, as_of="2026-01-10", expiry_within_days=30)
    assert report["totals"]["expired"] == 1
    assert [e["code"] for e in report["expiring_soon"]] == ["MSK-2"]
    assert report["totals"]["outstanding_units"] == 2
    assert report["totals"]["below_reorder"] == 1
    assert "hidden drawer" not in str(report)
    assert ppe.list_issues(store, outstanding_only=True)[0]["outstanding"] == 2
    assert ppe.list_items(store, kind="mask", status="active")
