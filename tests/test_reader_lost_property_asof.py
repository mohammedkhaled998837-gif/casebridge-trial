"""Past-day lost-property list and report stand on that day.

Hand numbers: LP-A found 2026-03-10, returned 2026-04-15; LP-B
found 2026-04-10. On 2026-03-31 only LP-A exists, stored for 21
days, so items 1, stored 1, returned 0, no return rate. On
2026-04-30 LP-A is returned and LP-B stored for 20 days.
"""

from casebridge import lost_property
from tests.conftest import ACTOR


def test_past_day_list_and_report_keep_that_day_queue(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    first = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-A",
        found_by_staff_id=attorney,
        category="clothing",
        found_on="2026-03-10",
        retention_days=90,
    )
    lost_property.add_item(
        store,
        ACTOR,
        reference="LP-B",
        found_by_staff_id=attorney,
        category="other",
        found_on="2026-04-10",
        retention_days=90,
    )
    lost_property.return_item(
        store,
        ACTOR,
        first["id"],
        owner_detail="Sam Lee",
        identity_checked=True,
        returned_on="2026-04-15",
    )

    march = lost_property.lost_property_report(store, as_of="2026-03-31")
    assert [(i["reference"], i["status"], i["days_stored"]) for i in march["items"]] == [
        ("LP-A", "stored", 21)
    ]
    assert march["items"][0]["resolved_on"] is None
    assert march["totals"]["items"] == 1
    assert march["totals"]["stored"] == 1
    assert march["totals"]["returned"] == 0
    assert march["totals"]["return_rate_percent"] is None
    assert march["stored_by_category"] == {"clothing": 1}
    stored = lost_property.list_items(store, status="stored", as_of="2026-03-31")
    assert [i["reference"] for i in stored] == ["LP-A"]
    assert lost_property.list_items(store, status="returned", as_of="2026-03-31") == []

    april = lost_property.lost_property_report(store, as_of="2026-04-30")
    assert [(i["reference"], i["status"], i["days_stored"]) for i in april["items"]] == [
        ("LP-A", "returned", 51),
        ("LP-B", "stored", 20),
    ]
    assert april["totals"]["returned"] == 1
    assert april["totals"]["return_rate_percent"] == 100.0
