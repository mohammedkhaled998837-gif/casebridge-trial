"""Clinic vehicle pool: bookings, odometer readings and defects.

Operations only. Vehicles are booked by named drivers for outreach
and clinic work; overlapping bookings for one vehicle are refused,
and a vehicle with an open critical defect, in maintenance, or with
inspection or insurance past due on the booking date cannot be
booked. Completing a booking records the odometer either side, so
distance is derived and never runs backwards, and updates the
vehicle odometer. Defects are reported by severity; a critical
defect takes the vehicle out of service until resolved. Registrations
and defect descriptions never export as a CSV register.
"""

from datetime import date

from . import entries, helpers, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

VEHICLE_STATUSES: tuple[str, ...] = ("active", "maintenance", "retired")
FUEL_KINDS = ("petrol", "diesel", "electric", "hybrid")
BOOKING_STATUSES: tuple[str, ...] = ("booked", "completed", "cancelled")
PURPOSE_KINDS = ("outreach", "clinic", "training", "other")
DEFECT_SEVERITIES = ("minor", "major", "critical")
DEFECT_STATUSES: tuple[str, ...] = ("open", "resolved")


def _open_critical(conn: entries.Conn, vehicle_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM vehicle_defects WHERE vehicle_id = ? AND status = 'open'"
        " AND severity = 'critical'",
        (vehicle_id,),
    ).fetchone()
    return int(row[0])


def vehicle_detail(
    conn: entries.Conn, vehicle_id: int, *, as_of: date | None = None
) -> entries.Record:
    day = as_of or date.today()
    vehicle = helpers.row_dict(helpers.get_row(conn, "pool_vehicles", vehicle_id))
    vehicle["open_critical_defects"] = _open_critical(conn, vehicle_id)
    vehicle["open_defects"] = helpers.row_count(
        conn, "vehicle_defects WHERE vehicle_id = ? AND status = 'open'", (vehicle_id,)
    )
    for field, key in (
        ("service_due_on", "service_overdue"),
        ("inspection_due_on", "inspection_overdue"),
        ("insurance_due_on", "insurance_overdue"),
    ):
        vehicle[key] = bool(vehicle[field] and str(vehicle[field]) < day.isoformat())
    vehicle["bookable"] = bool(
        vehicle["status"] == "active"
        and vehicle["open_critical_defects"] == 0
        and not vehicle["inspection_overdue"]
        and not vehicle["insurance_overdue"]
    )
    return vehicle


def add_vehicle(
    store: Store,
    actor: str,
    *,
    code: str,
    registration: str = "",
    make_model: str = "",
    seats: int = 5,
    fuel_kind: str = "petrol",
    odometer_km: int = 0,
    service_due_on: object = None,
    inspection_due_on: object = None,
    insurance_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).upper()
    registration = validation.optional_text(registration, "registration", max_len=30)
    make_model = validation.optional_text(make_model, "make_model", max_len=120)
    seats = validation.require_int(seats, "seats", minimum=1, maximum=60)
    fuel_kind = validation.require_choice(fuel_kind, "fuel_kind", FUEL_KINDS)
    odometer_km = validation.require_int(odometer_km, "odometer_km", minimum=0, maximum=10_000_000)
    dues = {
        name: (validation.parse_date(value, name).isoformat() if value is not None else None)
        for name, value in (
            ("service_due_on", service_due_on),
            ("inspection_due_on", inspection_due_on),
            ("insurance_due_on", insurance_due_on),
        )
    }
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM pool_vehicles WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"pool vehicle {code} already exists")
        vehicle_id = helpers.insert_fields(
            conn,
            "pool_vehicles",
            "code registration make_model seats fuel_kind odometer_km "
            "service_due_on inspection_due_on insurance_due_on note",
            (
                code,
                registration,
                make_model,
                seats,
                fuel_kind,
                odometer_km,
                dues["service_due_on"],
                dues["inspection_due_on"],
                dues["insurance_due_on"],
                note,
            ),
        )
        helpers.audit(conn, actor, "vehicle.add", "pool_vehicles", vehicle_id, code)
        return vehicle_detail(conn, vehicle_id)


def transition_vehicle(
    store: Store, actor: str, vehicle_id: int, *, to_status: str, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "to_status", VEHICLE_STATUSES)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        vehicle = helpers.get_row(conn, "pool_vehicles", vehicle_id)
        if vehicle["status"] == to_status:
            raise StateError(f"vehicle {vehicle_id} is already {to_status}")
        if to_status == "retired":
            live = conn.execute(
                "SELECT COUNT(*) FROM vehicle_bookings WHERE vehicle_id = ? AND status = 'booked'",
                (vehicle_id,),
            ).fetchone()[0]
            if int(live):
                raise RuleError("vehicle still has live bookings; cancel them first")
        helpers.update_fields(
            conn,
            "pool_vehicles",
            vehicle_id,
            "status note",
            (to_status, note or str(vehicle["note"])),
        )
        helpers.audit(conn, actor, "vehicle.transition", "pool_vehicles", vehicle_id, to_status)
        return vehicle_detail(conn, vehicle_id)


def booking_detail(conn: entries.Conn, booking_id: int) -> entries.Record:
    booking = helpers.row_dict(helpers.get_row(conn, "vehicle_bookings", booking_id))
    vehicle = helpers.get_row(conn, "pool_vehicles", int(booking["vehicle_id"]))
    booking["vehicle_code"] = str(vehicle["code"])
    start, end = booking["start_odometer_km"], booking["end_odometer_km"]
    booking["distance_km"] = (
        int(end) - int(start) if start is not None and end is not None else None
    )
    return booking


def book_vehicle(
    store: Store,
    actor: str,
    *,
    vehicle_id: int,
    driver_staff_id: int,
    starts_at: object,
    ends_at: object,
    purpose_kind: str = "outreach",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    purpose_kind = validation.require_choice(purpose_kind, "purpose_kind", PURPOSE_KINDS)
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        vehicle = vehicle_detail(conn, vehicle_id, as_of=starts.date())
        if vehicle["status"] != "active":
            raise StateError(f"vehicle {vehicle['code']} is {vehicle['status']}")
        if vehicle["open_critical_defects"]:
            raise RuleError(f"vehicle {vehicle['code']} has an open critical defect")
        for field, label in (
            ("inspection_due_on", "inspection"),
            ("insurance_due_on", "insurance"),
        ):
            if vehicle[field] and str(vehicle[field]) < starts.date().isoformat():
                raise RuleError(f"vehicle {vehicle['code']} {label} was due {vehicle[field]}")
        helpers.active_staff(conn, driver_staff_id)
        clash = helpers.overlapping_rows(
            conn.execute(
                "SELECT id, starts_at, ends_at FROM vehicle_bookings"
                " WHERE vehicle_id = ? AND status = 'booked'",
                (vehicle_id,),
            ).fetchall(),
            starts,
            ends,
        )
        if clash:
            raise RuleError(f"vehicle {vehicle['code']} is already booked over that time")
        booking_id = helpers.insert_fields(
            conn,
            "vehicle_bookings",
            "vehicle_id driver_staff_id purpose_kind starts_at ends_at note",
            (vehicle_id, driver_staff_id, purpose_kind, starts.isoformat(), ends.isoformat(), note),
        )
        helpers.audit(conn, actor, "vehicle.book", "vehicle_bookings", booking_id, "")
        return booking_detail(conn, booking_id)


def complete_booking(
    store: Store,
    actor: str,
    booking_id: int,
    *,
    start_odometer_km: int,
    end_odometer_km: int,
    fuel_added_ml: int = 0,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    start_odometer_km = validation.require_int(
        start_odometer_km, "start_odometer_km", 0, 10_000_000
    )
    end_odometer_km = validation.require_int(
        end_odometer_km, "end_odometer_km", minimum=0, maximum=10_000_000
    )
    if end_odometer_km < start_odometer_km:
        raise ValidationError("end odometer cannot be below start odometer")
    fuel_added_ml = validation.require_int(
        fuel_added_ml, "fuel_added_ml", minimum=0, maximum=1_000_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        booking = helpers.get_row(conn, "vehicle_bookings", booking_id)
        if booking["status"] != "booked":
            raise StateError(f"vehicle booking {booking_id} is {booking['status']}")
        vehicle = helpers.get_row(conn, "pool_vehicles", int(booking["vehicle_id"]))
        if start_odometer_km < int(vehicle["odometer_km"]):
            raise RuleError(
                f"start odometer {start_odometer_km} is below the vehicle's"
                f" recorded {vehicle['odometer_km']}"
            )
        helpers.update_fields(
            conn,
            "vehicle_bookings",
            booking_id,
            "status start_odometer_km end_odometer_km fuel_added_ml note",
            (
                "completed",
                start_odometer_km,
                end_odometer_km,
                fuel_added_ml,
                note or str(booking["note"]),
            ),
        )
        helpers.update_fields(
            conn, "pool_vehicles", int(booking["vehicle_id"]), "odometer_km", (end_odometer_km,)
        )
        helpers.audit(conn, actor, "vehicle.booking_complete", "vehicle_bookings", booking_id, "")
        return booking_detail(conn, booking_id)


def cancel_booking(store: Store, actor: str, booking_id: int, *, reason: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason", max_len=500)
    with store.write() as conn:
        booking = helpers.get_row(conn, "vehicle_bookings", booking_id)
        if booking["status"] != "booked":
            raise StateError(f"vehicle booking {booking_id} is {booking['status']}")
        helpers.update_fields(
            conn, "vehicle_bookings", booking_id, "status cancel_reason", ("cancelled", reason)
        )
        helpers.audit(conn, actor, "vehicle.booking_cancel", "vehicle_bookings", booking_id, "")
        return booking_detail(conn, booking_id)


def report_defect(
    store: Store,
    actor: str,
    *,
    vehicle_id: int,
    reported_by_staff_id: int,
    severity: str,
    description: str,
    reported_on: object = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    severity = validation.require_choice(severity, "severity", DEFECT_SEVERITIES)
    description = validation.require_text(description, "description", max_len=1000)
    day = validation.parse_date(reported_on, "reported_on") if reported_on else date.today()
    with store.write() as conn:
        vehicle = helpers.get_row(conn, "pool_vehicles", vehicle_id)
        if vehicle["status"] == "retired":
            raise StateError(f"vehicle {vehicle['code']} is retired")
        helpers.active_staff(conn, reported_by_staff_id)
        defect_id = helpers.insert_fields(
            conn,
            "vehicle_defects",
            "vehicle_id reported_by_staff_id severity description reported_on",
            (vehicle_id, reported_by_staff_id, severity, description, day.isoformat()),
        )
        if severity == "critical":
            helpers.update_fields(conn, "pool_vehicles", vehicle_id, "status", ("maintenance",))
        helpers.audit(conn, actor, "vehicle.defect_report", "vehicle_defects", defect_id, severity)
        return defect_detail(conn, defect_id)


def defect_detail(conn: entries.Conn, defect_id: int) -> entries.Record:
    defect = helpers.row_dict(helpers.get_row(conn, "vehicle_defects", defect_id))
    vehicle = helpers.get_row(conn, "pool_vehicles", int(defect["vehicle_id"]))
    defect["vehicle_code"] = str(vehicle["code"])
    return defect


def resolve_defect(
    store: Store, actor: str, defect_id: int, *, resolution_note: str, on: object = None
) -> entries.Record:
    actor = helpers.require_actor(actor)
    resolution_note = validation.require_text(resolution_note, "resolution_note", max_len=1000)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    with store.write() as conn:
        defect = helpers.get_row(conn, "vehicle_defects", defect_id)
        if defect["status"] != "open":
            raise StateError(f"vehicle defect {defect_id} is {defect['status']}")
        if day.isoformat() < str(defect["reported_on"]):
            raise ValidationError("resolved_on cannot be before reported_on")
        helpers.update_fields(
            conn,
            "vehicle_defects",
            defect_id,
            "status resolved_on resolution_note",
            ("resolved", day.isoformat(), resolution_note),
        )
        vehicle_id = int(defect["vehicle_id"])
        vehicle = helpers.get_row(conn, "pool_vehicles", vehicle_id)
        if vehicle["status"] == "maintenance" and _open_critical(conn, vehicle_id) == 0:
            helpers.update_fields(conn, "pool_vehicles", vehicle_id, "status", ("active",))
        helpers.audit(conn, actor, "vehicle.defect_resolve", "vehicle_defects", defect_id, "")
        return defect_detail(conn, defect_id)


def record_service(
    store: Store,
    actor: str,
    vehicle_id: int,
    *,
    service_due_on: object,
    odometer_km: int | None = None,
    inspection_due_on: object = None,
    insurance_due_on: object = None,
    note: str = "",
) -> entries.Record:
    """Record a service and the next due dates it sets."""
    actor = helpers.require_actor(actor)
    service_due = validation.parse_date(service_due_on, "service_due_on")
    inspection = (
        validation.parse_date(inspection_due_on, "inspection_due_on")
        if inspection_due_on is not None
        else None
    )
    insurance = (
        validation.parse_date(insurance_due_on, "insurance_due_on")
        if insurance_due_on is not None
        else None
    )
    if odometer_km is not None:
        odometer_km = validation.require_int(
            odometer_km, "odometer_km", minimum=0, maximum=10_000_000
        )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        vehicle = helpers.get_row(conn, "pool_vehicles", vehicle_id)
        if vehicle["status"] == "retired":
            raise StateError(f"vehicle {vehicle['code']} is retired")
        if odometer_km is not None and odometer_km < int(vehicle["odometer_km"]):
            raise RuleError("service odometer cannot be below the recorded odometer")
        helpers.update_fields(
            conn,
            "pool_vehicles",
            vehicle_id,
            "service_due_on inspection_due_on insurance_due_on odometer_km note",
            (
                service_due.isoformat(),
                inspection.isoformat() if inspection else vehicle["inspection_due_on"],
                insurance.isoformat() if insurance else vehicle["insurance_due_on"],
                odometer_km if odometer_km is not None else int(vehicle["odometer_km"]),
                note or str(vehicle["note"]),
            ),
        )
        helpers.audit(
            conn, actor, "vehicle.service", "pool_vehicles", vehicle_id, service_due.isoformat()
        )
        return vehicle_detail(conn, vehicle_id)


# Listings/report live in vehicle_reports (file-size seam); re-exported
# here so callers keep one import surface.
from .vehicle_reports import (  # noqa: E402
    list_bookings as list_bookings,
    list_defects as list_defects,
    list_vehicles as list_vehicles,
    vehicle_report as vehicle_report,
)
