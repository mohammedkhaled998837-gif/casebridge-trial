"""Lost property: retention-gated return, disposal and donation."""

import pytest

from casebridge import lost_property
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_minimum_retention_for_valuables_and_documents(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    with pytest.raises(ValidationError):
        lost_property.add_item(
            store,
            ACTOR,
            reference="LP-1",
            found_by_staff_id=attorney,
            category="valuables",
            retention_days=30,
        )
    with pytest.raises(ValidationError):
        lost_property.add_item(
            store,
            ACTOR,
            reference="LP-2",
            found_by_staff_id=attorney,
            category="documents",
            retention_days=7,
        )
    item = lost_property.add_item(
        store,
        ACTOR,
        reference="lp-3",
        found_by_staff_id=attorney,
        category="valuables",
        found_on="2026-01-01",
        retention_days=90,
    )
    assert item["reference"] == "LP-3"
    assert item["retention_deadline_on"] == "2026-04-01"
    with pytest.raises(RuleError):
        lost_property.add_item(store, ACTOR, reference="LP-3", found_by_staff_id=attorney)


def test_return_requires_identity_check(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    item = lost_property.add_item(
        store, ACTOR, reference="LP-4", found_by_staff_id=attorney, found_on="2026-01-01"
    )
    with pytest.raises(ValidationError):
        lost_property.return_item(
            store, ACTOR, item["id"], owner_detail="Sam Lee", identity_checked=False
        )
    returned = lost_property.return_item(
        store,
        ACTOR,
        item["id"],
        owner_detail="Sam Lee",
        identity_checked=True,
        returned_on="2026-01-10",
    )
    assert returned["status"] == "returned"
    with pytest.raises(StateError):
        lost_property.return_item(
            store, ACTOR, item["id"], owner_detail="Sam Lee", identity_checked=True
        )


def test_disposal_waits_for_retention_except_hazardous(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    coat = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-5",
        found_by_staff_id=attorney,
        category="clothing",
        found_on="2026-01-01",
        retention_days=90,
    )
    with pytest.raises(StateError):
        lost_property.resolve_item(
            store,
            ACTOR,
            coat["id"],
            outcome="donated",
            resolution_detail="Charity shop",
            resolved_on="2026-02-01",
        )
    donated = lost_property.resolve_item(
        store,
        ACTOR,
        coat["id"],
        outcome="donated",
        resolution_detail="Charity shop",
        resolved_on="2026-04-01",
    )
    assert donated["status"] == "donated"
    chemicals = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-6",
        found_by_staff_id=attorney,
        category="hazardous",
        found_on="2026-01-01",
        retention_days=90,
    )
    with pytest.raises(ValidationError):
        lost_property.resolve_item(
            store,
            ACTOR,
            chemicals["id"],
            outcome="donated",
            resolution_detail="Charity shop",
            resolved_on="2026-01-02",
        )
    disposed = lost_property.resolve_item(
        store,
        ACTOR,
        chemicals["id"],
        outcome="disposed",
        resolution_detail="Hazardous waste",
        resolved_on="2026-01-02",
    )
    assert disposed["status"] == "disposed"


def test_report_retention_passed_and_return_rate(clinic):
    store, attorney = clinic["store"], clinic["attorney"]["id"]
    old = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-7",
        found_by_staff_id=attorney,
        category="electronics",
        found_on="2026-01-01",
        retention_days=90,
        description_detail="Black phone, cracked screen",
    )
    fresh = lost_property.add_item(
        store,
        ACTOR,
        reference="LP-8",
        found_by_staff_id=attorney,
        category="clothing",
        found_on="2026-05-20",
        retention_days=90,
    )
    lost_property.return_item(
        store,
        ACTOR,
        fresh["id"],
        owner_detail="Jo Kim",
        identity_checked=True,
        returned_on="2026-05-25",
    )
    report = lost_property.lost_property_report(store, as_of="2026-06-01")
    assert [e["reference"] for e in report["retention_passed"]] == ["LP-7"]
    assert report["stored_by_category"] == {"electronics": 1}
    assert report["totals"]["return_rate_percent"] == 100.0
    assert "cracked screen" not in str(report)
    assert old["id"] == report["longest_stored"][0]["item_id"]
