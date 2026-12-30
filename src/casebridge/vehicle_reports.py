"""Vehicle pool listings and report (split at the file-size seam).

Report entries omit registrations and defect descriptions.
"""

from datetime import date

from . import helpers, listing
from .entries import Record
from .store import Store
from .vehicle_pool import (
    BOOKING_STATUSES,
    DEFECT_STATUSES,
    VEHICLE_STATUSES,
    booking_detail,
    defect_detail,
    vehicle_detail,
)

list_vehicles = listing.detail_lister(
    "pool_vehicles|code|status:str? as_of:object",
    vehicle_detail,
    ("choice:status;day", VEHICLE_STATUSES),
)


list_bookings = listing.detail_lister(
    "vehicle_bookings|starts_at, id|status:str? vehicle_id:int?",
    booking_detail,
    ("choice:status;parent:vehicle_id:pool_vehicles", BOOKING_STATUSES),
)


list_defects = listing.detail_lister(
    "vehicle_defects|reported_on, id|status:str? vehicle_id:int?",
    defect_detail,
    ("choice:status;parent:vehicle_id:pool_vehicles", DEFECT_STATUSES),
)


def _vehicle_report_body(store: Store, day: date) -> Record:
    vehicles = list_vehicles(store, as_of=day)
    bookings = list_bookings(store)
    defects = list_defects(store)
    # Report entries omit registrations and defect descriptions.
    entries = helpers.project_all(
        vehicles,
        "vehicle_id=id code status seats fuel_kind odometer_km bookable open_defects "
        "open_critical_defects service_due_on inspection_due_on insurance_due_on",
    )
    completed = [b for b in bookings if b["status"] == "completed"]
    return {
        "as_of": day.isoformat(),
        "vehicles": entries,
        "unbookable": [e for e in entries if e["status"] != "retired" and not e["bookable"]],
        "open_critical_defects": [
            {
                "defect_id": d["id"],
                "vehicle_code": d["vehicle_code"],
                "reported_on": d["reported_on"],
            }
            for d in defects
            if d["status"] == "open" and d["severity"] == "critical"
        ],
        "totals": {
            "vehicles": len(entries),
            "bookable": sum(1 for e in entries if e["bookable"]),
            "in_maintenance": helpers.status_count(entries, "maintenance"),
            "live_bookings": helpers.status_count(bookings, "booked"),
            "completed_bookings": len(completed),
            "distance_km": sum(int(b["distance_km"] or 0) for b in completed),
            "fuel_added_ml": helpers.field_sum(completed, "fuel_added_ml"),
            "open_defects": helpers.status_count(defects, "open"),
            "open_critical_defects": sum(
                1 for d in defects if d["status"] == "open" and d["severity"] == "critical"
            ),
        },
    }


vehicle_report = listing.report_maker(_vehicle_report_body)
