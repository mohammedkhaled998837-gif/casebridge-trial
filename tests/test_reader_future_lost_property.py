"""Future-dated lost property steps are refused by field name.

Hand calculation: an item found 100 days ago with 90 retention days
passed its deadline 10 days ago. A return or donation dated 17 days
ahead must be refused and leave it stored; the same steps today
record exactly once. A find dated 17 days ahead records nothing.
"""

from datetime import date, timedelta

import pytest

from casebridge import lost_property
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_found_return_and_resolve_are_refused(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    old = (today - timedelta(days=100)).isoformat()

    with pytest.raises(ValidationError, match="found_on cannot be in the future"):
        lost_property.add_item(
            store,
            ACTOR,
            reference="LP-F1",
            found_by_staff_id=attorney,
            category="clothing",
            found_on=future,
            retention_days=0,
        )
    assert lost_property.lost_property_report(store)["totals"]["items"] == 0

    coat = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-F2",
        found_by_staff_id=attorney,
        category="clothing",
        found_on=old,
        retention_days=90,
    )
    assert coat["retention_deadline_on"] == (today - timedelta(days=10)).isoformat()
    assert coat["retention_passed"] is True
    with pytest.raises(ValidationError, match="returned_on cannot be in the future"):
        lost_property.return_item(
            store,
            ACTOR,
            coat["id"],
            owner_detail="Sam Lee",
            identity_checked=True,
            returned_on=future,
        )
    with pytest.raises(ValidationError, match="resolved_on cannot be in the future"):
        lost_property.resolve_item(
            store,
            ACTOR,
            coat["id"],
            outcome="donated",
            resolution_detail="Charity shop",
            resolved_on=future,
        )
    report = lost_property.lost_property_report(store)
    assert report["totals"] == {
        "items": 1,
        "stored": 1,
        "returned": 0,
        "disposed": 0,
        "donated": 0,
        "retention_passed": 1,
        "return_rate_percent": None,
    }

    returned = lost_property.return_item(
        store,
        ACTOR,
        coat["id"],
        owner_detail="Sam Lee",
        identity_checked=True,
        returned_on=today.isoformat(),
    )
    assert returned["status"] == "returned"
    assert returned["resolved_on"] == today.isoformat()
