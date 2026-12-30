"""Future-dated PPE movements are refused by name (money-seven case 3).

Hand calculation: stock 10. A future issue of 4 must be refused and
leave available 10 with no issue recorded. Issuing 4 today leaves
available 6. A future return of 1 and a future write-off must be
refused and leave outstanding 4 and stock 10. Returning 1 today
leaves outstanding 3; writing the rest off today shrinks stock to
10 - 3 = 7.
"""

from datetime import date, timedelta

import pytest

from casebridge import ppe
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_ppe_movements_refused(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    future = (date.today() + timedelta(days=17)).isoformat()
    item = ppe.add_item(store, ACTOR, code="GLV-M", stock_quantity=10)
    with pytest.raises(ValidationError, match="issued_on cannot be in the future"):
        ppe.issue_item(store, ACTOR, item["id"], staff_id=staff, quantity=4, issued_on=future)
    assert ppe.list_items(store)[0]["available"] == 10
    assert ppe.list_issues(store) == []
    issue = ppe.issue_item(store, ACTOR, item["id"], staff_id=staff, quantity=4)
    assert issue["available_after"] == 6
    with pytest.raises(ValidationError, match="returned_on cannot be in the future"):
        ppe.return_item(store, ACTOR, issue["id"], quantity=1, returned_on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        ppe.write_off_issue(store, ACTOR, issue["id"], note="consumed", on=future)
    assert ppe.list_issues(store)[0]["outstanding"] == 4
    assert ppe.list_items(store)[0]["stock_quantity"] == 10
    returned = ppe.return_item(store, ACTOR, issue["id"], quantity=1)
    assert returned["outstanding_after"] == 3
    ppe.write_off_issue(store, ACTOR, issue["id"], note="consumed")
    after = ppe.list_items(store)[0]
    assert after["stock_quantity"] == 7 and after["available"] == 7
