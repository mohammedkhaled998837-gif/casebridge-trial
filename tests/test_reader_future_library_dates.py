"""Future-dated library custody movements are refused by name.

Hand calculation: an item with 2 copies and a 14-day loan period.
A loan dated 17 days from today must record nothing, so both copies
stay available. A loan today leaves 1 available; returning it with a
future date must leave it outstanding (still 1 available, not 2),
and marking a second loan lost with a future date must leave
copies_total at 2. Returning and losing with today's date then work:
one returned, one lost, copies_total 1, available 1, outstanding 0.
"""

from datetime import date, timedelta

import pytest

from casebridge import library
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_loan_return_and_lost_refused_by_name(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    item = library.add_item(store, ACTOR, code="BK-9", title="Guide", copies_total=2, loan_days=14)

    with pytest.raises(ValidationError, match="loaned_on cannot be in the future"):
        library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on=future)
    detail = library.list_items(store)[0]
    assert detail["available"] == 2 and detail["outstanding"] == 0

    loan = library.loan_item(store, ACTOR, item["id"], staff_id=staff, loaned_on=today.isoformat())
    assert loan["available_after"] == 1
    assert loan["due_on"] == (today + timedelta(days=14)).isoformat()

    with pytest.raises(ValidationError, match="returned_on cannot be in the future"):
        library.return_loan(store, ACTOR, loan["id"], returned_on=future)
    detail = library.list_items(store)[0]
    assert detail["available"] == 1 and detail["outstanding"] == 1

    second = library.loan_item(
        store, ACTOR, item["id"], staff_id=staff, loaned_on=today.isoformat()
    )
    with pytest.raises(ValidationError, match="lost_on cannot be in the future"):
        library.mark_lost(store, ACTOR, second["id"], note="lost", lost_on=future)
    detail = library.list_items(store)[0]
    assert detail["copies_total"] == 2 and detail["outstanding"] == 2

    returned = library.return_loan(store, ACTOR, loan["id"], returned_on=today.isoformat())
    assert returned["status"] == "returned" and returned["days_late"] == 0
    lost = library.mark_lost(store, ACTOR, second["id"], note="lost on visit")
    assert lost["status"] == "lost"
    detail = library.list_items(store)[0]
    assert detail["copies_total"] == 1
    assert detail["available"] == 1 and detail["outstanding"] == 0
