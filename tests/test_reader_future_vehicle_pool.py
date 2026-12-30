"""Future vehicle movements must not land today (money-seven case 3).

Hand calculation: a booking 17 days ahead completed today would move
the odometer 50000 -> 50120 (120 km) for a trip that has not happened;
a critical defect reported 17 days ahead would take the vehicle out
of service today; resolving a defect 17 days ahead would close it
today. All three are refused by field name with zero recording, the
future booking itself stays a legitimate plan that can be cancelled,
and the same steps today record once: 120 km, odometer 50120.
"""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from casebridge import vehicle_pool
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_vehicle_movements_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = today + timedelta(days=17)
    due = (today + timedelta(days=180)).isoformat()
    vehicle = vehicle_pool.add_vehicle(
        store, ACTOR, code="VAN-9", odometer_km=50000, inspection_due_on=due, insurance_due_on=due
    )
    starts = datetime.combine(future, time(9), tzinfo=timezone.utc)
    booking = vehicle_pool.book_vehicle(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        driver_staff_id=clinic["attorney"]["id"],
        starts_at=starts.isoformat(),
        ends_at=starts.replace(hour=12).isoformat(),
    )
    with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
        vehicle_pool.complete_booking(
            store, ACTOR, booking["id"], start_odometer_km=50000, end_odometer_km=50120
        )
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        vehicle_pool.report_defect(
            store,
            ACTOR,
            vehicle_id=vehicle["id"],
            reported_by_staff_id=clinic["attorney"]["id"],
            severity="critical",
            description="brakes",
            reported_on=future.isoformat(),
        )
    defect = vehicle_pool.report_defect(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="minor",
        description="lamp",
        reported_on=today.isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        vehicle_pool.resolve_defect(
            store, ACTOR, defect["id"], resolution_note="fixed", on=future.isoformat()
        )
    listed = vehicle_pool.list_vehicles(store)[0]
    assert listed["status"] == "active"
    assert listed["odometer_km"] == 50000
    assert listed["open_defects"] == 1
    # Cancelling the future booking is a plan change and stays allowed.
    cancelled = vehicle_pool.cancel_booking(store, ACTOR, booking["id"], reason="moved")
    assert cancelled["status"] == "cancelled"
    # The same trip today records once: 50120 - 50000 = 120 km.
    past = datetime.combine(today - timedelta(days=1), time(9), tzinfo=timezone.utc)
    today_booking = vehicle_pool.book_vehicle(
        store,
        ACTOR,
        vehicle_id=vehicle["id"],
        driver_staff_id=clinic["attorney"]["id"],
        starts_at=past.isoformat(),
        ends_at=past.replace(hour=12).isoformat(),
    )
    done = vehicle_pool.complete_booking(
        store, ACTOR, today_booking["id"], start_odometer_km=50000, end_odometer_km=50120
    )
    assert done["distance_km"] == 120
    assert vehicle_pool.list_vehicles(store)[0]["odometer_km"] == 50120
    resolved = vehicle_pool.resolve_defect(
        store, ACTOR, defect["id"], resolution_note="fixed", on=today.isoformat()
    )
    assert resolved["status"] == "resolved"
