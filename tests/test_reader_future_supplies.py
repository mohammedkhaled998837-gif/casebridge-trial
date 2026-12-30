"""Future-dated supply movements, counts and variance resolutions.

Hand calculation: a receipt of 10 today leaves stock 10. A receipt
of 5 dated 17 days ahead must be refused by name and leave stock
10 (not 15). A count dated ahead must be refused and record
nothing. Counting 7 today against expected 10 is a variance of
-3; resolving it dated ahead must be refused and leave stock 10
with the variance open, and resolving today leaves stock 7 with
no unresolved variance.
"""

from datetime import date, timedelta

import pytest

from casebridge import supplies
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_supply_steps_refused_by_name(clinic):
    store = clinic["store"]
    item = supplies.add_item(store, ACTOR, code="TONER-1", name="Toner", category="printing")
    future = (date.today() + timedelta(days=17)).isoformat()
    detail = supplies.record_movement(store, ACTOR, item_id=item["id"], kind="receipt", quantity=10)
    assert detail["stock_on_hand"] == 10
    with pytest.raises(ValidationError, match="occurred_on cannot be in the future"):
        supplies.record_movement(
            store, ACTOR, item_id=item["id"], kind="receipt", quantity=5, occurred_on=future
        )
    with pytest.raises(ValidationError, match="counted_on cannot be in the future"):
        supplies.count_item(
            store,
            ACTOR,
            item_id=item["id"],
            counted_qty=7,
            counter_staff_id=clinic["supervisor"]["id"],
            counted_on=future,
        )
    detail = supplies.count_item(
        store, ACTOR, item_id=item["id"], counted_qty=7, counter_staff_id=clinic["supervisor"]["id"]
    )
    assert detail["variance_qty"] == -3
    assert detail["stock_on_hand"] == 10
    assert detail["movement_count"] == 1
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        supplies.resolve_count_variance(
            store, ACTOR, detail["count_id"], resolution_note="Shelf check", on=future
        )
    resolved = supplies.resolve_count_variance(
        store, ACTOR, detail["count_id"], resolution_note="Shelf check"
    )
    assert resolved["stock_on_hand"] == 7
    assert resolved["unresolved_variances"] == 0
