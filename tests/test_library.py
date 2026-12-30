"""Resource library items, loans, returns, lost copies and report."""

import pytest

from casebridge import library
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_loan_cycle_derived_availability(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = library.add_item(
        store,
        ACTOR,
        code="bk-1",
        title="Housing guide",
        copies_total=2,
        loan_days=14,
        shelf_detail="secret shelf",
    )
    assert item["available"] == 2 and item["outstanding"] == 0
    with pytest.raises(RuleError):
        library.add_item(store, ACTOR, code="BK-1", title="Duplicate")
    loan = library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on="2026-01-05")
    assert loan["due_on"] == "2026-01-19" and loan["available_after"] == 1
    second = library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on="2026-01-06")
    assert second["available_after"] == 0
    with pytest.raises(RuleError):  # no copies left
        library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on="2026-01-07")
    with pytest.raises(RuleError):  # cannot withdraw with loans out
        library.withdraw_item(store, ACTOR, item["id"], note="old edition")
    with pytest.raises(ValidationError):  # return before loan
        library.return_loan(store, ACTOR, loan["id"], returned_on="2026-01-01")
    returned = library.return_loan(store, ACTOR, loan["id"], returned_on="2026-01-25")
    assert returned["status"] == "returned" and returned["days_late"] == 6
    with pytest.raises(StateError):
        library.return_loan(store, ACTOR, loan["id"], returned_on="2026-01-26")
    detail = library.list_items(store, as_of="2026-01-25")[0]
    assert detail["available"] == 1 and detail["overdue_loans"] == 1
    report = library.library_report(store, as_of="2026-01-25")
    assert report["totals"]["outstanding_loans"] == 1
    assert report["totals"]["overdue_loans"] == 1
    assert "secret shelf" not in str(report)


def test_lost_shrinks_copies_and_withdraw(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    item = library.add_item(store, ACTOR, code="FRM-1", title="Form pack", kind="form_pack")
    grown = library.add_copies(store, ACTOR, item["id"], copies=1)
    assert grown["copies_total"] == 2 and grown["available"] == 2
    loan = library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on="2026-01-05")
    with pytest.raises(ValidationError):
        library.mark_lost(store, ACTOR, loan["id"], note="lost", lost_on="2026-01-01")
    lost = library.mark_lost(store, ACTOR, loan["id"], note="lost on visit", lost_on="2026-01-20")
    assert lost["status"] == "lost"
    detail = library.list_items(store)[0]
    assert detail["copies_total"] == 1 and detail["available"] == 1
    loans = library.list_loans(store, status="lost")
    assert [entry["id"] for entry in loans] == [loan["id"]]
    withdrawn = library.withdraw_item(store, ACTOR, item["id"], note="superseded")
    assert withdrawn["status"] == "withdrawn"
    with pytest.raises(StateError):
        library.loan_item(store, ACTOR, item["id"], staff_id=staff)
    with pytest.raises(StateError):
        library.add_copies(store, ACTOR, item["id"], copies=1)
    with pytest.raises(ValidationError):
        library.list_items(store, kind="scroll")
