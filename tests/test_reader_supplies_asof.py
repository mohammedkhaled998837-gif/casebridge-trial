"""Supply stock as of a past day keeps that day's quantity.

Hand calculation: a receipt of 100 on 2026-03-15 and an issue of
30 on 2026-04-10 leave 70 in April, but March still held 100.
Counting 100 on 2026-03-31 is therefore balanced (variance 0),
not a variance of +30 against April's stock. A second count of
95 on 2026-03-31 is a variance of -5; resolving it on
2026-04-12 leaves it open in the March view and closed in April,
with April stock 65 (100 - 30 - 5).
"""

from casebridge import supplies
from tests.conftest import ACTOR


def test_supply_stock_and_counts_as_of_past_day(clinic):
    store = clinic["store"]
    item = supplies.add_item(
        store,
        ACTOR,
        code="PAPER-ASOF",
        name="Paper",
        category="printing",
        unit="ream",
        reorder_level=5,
        target_level=120,
    )
    supplies.record_movement(
        store, ACTOR, item_id=item["id"], kind="receipt", quantity=100, occurred_on="2026-03-15"
    )
    supplies.record_movement(
        store,
        ACTOR,
        item_id=item["id"],
        kind="issue",
        quantity=30,
        occurred_on="2026-04-10",
        staff_id=clinic["supervisor"]["id"],
    )

    march = supplies.list_items(store, as_of="2026-03-31")[0]
    assert march["stock_on_hand"] == 100
    assert march["movement_count"] == 1
    assert march["counts"] == []
    report = supplies.supplies_report(store, as_of="2026-03-31")
    assert report["items"][0]["stock_on_hand"] == 100
    assert report["totals"]["unresolved_variances"] == 0

    balanced = supplies.count_item(
        store,
        ACTOR,
        item_id=item["id"],
        counted_qty=100,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-03-31",
    )
    assert balanced["variance_qty"] == 0
    assert balanced["stock_on_hand"] == 100

    short = supplies.count_item(
        store,
        ACTOR,
        item_id=item["id"],
        counted_qty=95,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-03-31",
    )
    assert short["variance_qty"] == -5
    supplies.resolve_count_variance(
        store, ACTOR, short["count_id"], resolution_note="Five reams water-damaged", on="2026-04-12"
    )

    march = supplies.list_items(store, as_of="2026-03-31")[0]
    assert march["stock_on_hand"] == 100
    assert march["unresolved_variances"] == 1
    assert march["last_counted_on"] == "2026-03-31"
    april = supplies.list_items(store, as_of="2026-04-30")[0]
    assert april["stock_on_hand"] == 65
    assert april["movement_count"] == 3
    assert april["unresolved_variances"] == 0
