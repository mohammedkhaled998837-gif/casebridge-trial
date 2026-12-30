"""Vehicle pool: booking clashes, odometer, critical defect gating."""

import pytest

from casebridge import vehicle_pool
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _vehicle(clinic, **overrides):
    kwargs = {
        "code": "VAN-1",
        "registration": "SECRET-PLATE",
        "odometer_km": 50000,
        "inspection_due_on": "2027-06-01",
        "insurance_due_on": "2027-06-01",
    }
    kwargs.update(overrides)
    return vehicle_pool.add_vehicle(clinic["store"], ACTOR, **kwargs)


def _book(clinic, vehicle_id, starts="2026-12-05T09:00:00+00:00", ends="2026-12-05T12:00:00+00:00"):
    return vehicle_pool.book_vehicle(
        clinic["store"],
        ACTOR,
        vehicle_id=vehicle_id,
        driver_staff_id=clinic["attorney"]["id"],
        starts_at=starts,
        ends_at=ends,
    )


def test_booking_clash_and_completion(clinic):
    store = clinic["store"]
    vehicle = _vehicle(clinic)
    booking = _book(clinic, vehicle["id"])
    with pytest.raises(RuleError):
        _book(
            clinic,
            vehicle["id"],
            starts="2026-12-05T11:00:00+00:00",
            ends="2026-12-05T13:00:00+00:00",
        )
    done = vehicle_pool.complete_booking(
        store,
        ACTOR,
        booking["id"],
        start_odometer_km=50000,
        end_odometer_km=50120,
        fuel_added_ml=20000,
    )
    assert done["distance_km"] == 120
    assert vehicle_pool.list_vehicles(store)[0]["odometer_km"] == 50120
    report = vehicle_pool.vehicle_report(store, as_of="2026-12-06")
    assert report["totals"]["distance_km"] == 120
    assert "SECRET-PLATE" not in str(report)


def test_odometer_never_backwards(clinic):
    store = clinic["store"]
    vehicle = _vehicle(clinic)
    booking = _book(clinic, vehicle["id"])
    with pytest.raises(ValidationError):
        vehicle_pool.complete_booking(
            store, ACTOR, booking["id"], start_odometer_km=50100, end_odometer_km=50050
        )
    with pytest.raises(RuleError):
        vehicle_pool.complete_booking(
            store, ACTOR, booking["id"], start_odometer_km=49900, end_odometer_km=50050
        )


def test_critical_defect_takes_vehicle_out(clinic):
    store = clinic["store"]
    vehicle = _vehicle(clinic)
    defect = vehicle_pool.report_defect(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="critical",
        description="brake warning light",
        reported_on="2026-12-04",
    )
    assert vehicle_pool.list_vehicles(store)[0]["status"] == "maintenance"
    with pytest.raises(StateError):
        _book(clinic, vehicle["id"])
    vehicle_pool.resolve_defect(
        store, ACTOR, defect["id"], resolution_note="pads replaced", on="2026-12-04"
    )
    assert vehicle_pool.list_vehicles(store)[0]["bookable"] is True


def test_expired_insurance_blocks_booking(clinic):
    vehicle = _vehicle(clinic, insurance_due_on="2026-12-01")
    with pytest.raises(RuleError):
        _book(clinic, vehicle["id"])


def test_record_service_updates_dues(clinic):
    store = clinic["store"]
    vehicle = _vehicle(clinic, insurance_due_on="2026-12-01")
    serviced = vehicle_pool.record_service(
        store,
        ACTOR,
        vehicle["id"],
        service_due_on="2027-12-01",
        odometer_km=50100,
        insurance_due_on="2027-12-01",
    )
    assert serviced["odometer_km"] == 50100
    assert serviced["bookable"] is True
    with pytest.raises(RuleError):
        vehicle_pool.record_service(
            store, ACTOR, vehicle["id"], service_due_on="2028-01-01", odometer_km=50000
        )
