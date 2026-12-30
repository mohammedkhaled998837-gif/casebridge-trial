"""Parking bays, permits, overlap guard and report."""

import pytest

from casebridge import parking
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def test_bay_permit_overlap_and_revoke(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    bay = parking.add_bay(
        store, ACTOR, code="b1", kind="accessible", location_detail="secret corner"
    )
    assert bay["code"] == "B1"
    with pytest.raises(RuleError):
        parking.add_bay(store, ACTOR, code="B1")
    with pytest.raises(ValidationError):  # staff permit needs staff_id
        parking.add_permit(store, ACTOR, bay["id"], starts_on="2026-01-05", ends_on="2026-01-31")
    with pytest.raises(ValidationError):  # visitor permit needs holder_name
        parking.add_permit(
            store,
            ACTOR,
            bay["id"],
            starts_on="2026-01-05",
            ends_on="2026-01-31",
            holder_kind="visitor",
        )
    with pytest.raises(ValidationError):  # ends before starts
        parking.add_permit(
            store, ACTOR, bay["id"], starts_on="2026-02-01", ends_on="2026-01-31", staff_id=staff
        )
    permit = parking.add_permit(
        store,
        ACTOR,
        bay["id"],
        starts_on="2026-01-05",
        ends_on="2026-01-31",
        staff_id=staff,
        vehicle_reg="ab12 cde",
    )
    with pytest.raises(RuleError):  # overlap
        parking.add_permit(
            store,
            ACTOR,
            bay["id"],
            starts_on="2026-01-31",
            ends_on="2026-02-15",
            holder_kind="visitor",
            holder_name="Hidden Visitor",
        )
    listed = parking.list_permits(store, bay_id=bay["id"], as_of="2026-01-10")
    assert listed[0]["live"] is True and listed[0]["expired"] is False
    assert "AB12" not in str(listed) and "secret" not in str(parking.list_bays(store))
    with pytest.raises(ValidationError):  # revoke before start
        parking.revoke_permit(store, ACTOR, permit["id"], reason="left", revoked_on="2026-01-01")
    revoked = parking.revoke_permit(
        store, ACTOR, permit["id"], reason="left", revoked_on="2026-01-15"
    )
    assert revoked["status"] == "revoked"
    with pytest.raises(StateError):
        parking.revoke_permit(store, ACTOR, permit["id"], reason="again")
    # Revocation frees the bay for a new overlapping permit.
    parking.add_permit(
        store,
        ACTOR,
        bay["id"],
        starts_on="2026-01-16",
        ends_on="2026-02-15",
        holder_kind="visitor",
        holder_name="Hidden Visitor",
    )


def test_bay_status_and_report(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    free = parking.add_bay(store, ACTOR, code="A1", kind="accessible")
    used = parking.add_bay(store, ACTOR, code="A2")
    parking.add_permit(
        store, ACTOR, used["id"], starts_on="2020-01-01", ends_on="2999-01-01", staff_id=staff
    )
    with pytest.raises(RuleError):  # live permit blocks out_of_service
        parking.set_bay_status(store, ACTOR, used["id"], status="out_of_service")
    with pytest.raises(StateError):  # already active
        parking.set_bay_status(store, ACTOR, free["id"], status="active")
    report = parking.parking_report(store, as_of="2026-01-10")
    assert report["totals"]["bays"] == 2
    assert report["totals"]["live_permits"] == 1
    assert report["totals"]["accessible_free"] == 1
    assert [b["code"] for b in report["free_bays"]] == ["A1"]
    parking.set_bay_status(store, ACTOR, free["id"], status="out_of_service", note="resurfacing")
    with pytest.raises(StateError):  # permit on out-of-service bay
        parking.add_permit(
            store, ACTOR, free["id"], starts_on="2026-02-01", ends_on="2026-02-28", staff_id=staff
        )
    with pytest.raises(ValidationError):
        parking.list_bays(store, kind="helipad")
