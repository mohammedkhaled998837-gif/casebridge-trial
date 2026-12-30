"""Outreach locations and mobile-clinic visit scheduling.

A location is a venue the clinic visits (community centre, library,
partner office, mobile stop). A visit is one scheduled trip there,
optionally linked to the clinic session run during it. Scheduling
refuses double-booking the venue, the vehicle, or the lead/driver
against other visits, appointments, and sessions, because a mobile
clinic that cannot physically be in two places must not be planned
as if it could. Operations only: visits coordinate attendance and
logistics, never case merits.
"""

from datetime import timedelta
from typing import Any

from . import helpers, listing, validation
from .audit_tail import audit_row
from .entries import Conn, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .session_rules import check_staff_free
from .store import Store

OPEN_VISIT_STATUSES = ("planned", "confirmed")


def _bool(value: object, field: str) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int) and value in (0, 1):
        return value
    raise ValidationError(f"{field} must be a boolean")


def add_location(
    store: Store,
    actor: str,
    *,
    name: str,
    kind: str = "community_venue",
    address: str = "",
    area: str = "",
    contact_name: str = "",
    contact: str = "",
    capacity: int = 0,
    step_free: bool = False,
    hearing_loop: bool = False,
    partner_id: int | None = None,
    note: str = "",
) -> Record:
    actor, name = helpers.actor_text(actor, name, "name")
    kind, capacity = helpers.choice_int(
        kind, "kind", validation.OUTREACH_LOCATION_KINDS, capacity, "capacity", 0, 1000
    )
    with store.write() as conn:
        helpers.check_ref(conn, "partners", partner_id)
        duplicate = conn.execute(
            "SELECT id FROM outreach_locations WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        ).fetchone()
        if duplicate:
            raise RuleError(f"outreach location '{name}' already exists (id {duplicate['id']})")
        return helpers.insert_row(
            conn,
            actor,
            "outreach_locations",
            "outreach.location_add",
            "name normalized_name kind address area contact_name contact capacity "
            "step_free hearing_loop partner_id note",
            (
                name,
                validation.normalize_name(name),
                kind,
                validation.optional_text(address, "address", max_len=500),
                validation.optional_text(area, "area", max_len=120),
                validation.optional_text(contact_name, "contact_name", max_len=200),
                validation.optional_text(contact, "contact", max_len=200),
                capacity,
                _bool(step_free, "step_free"),
                _bool(hearing_loop, "hearing_loop"),
                partner_id,
                validation.optional_text(note, "note"),
            ),
            audit_detail=name,
        )


list_locations = listing.row_lister(
    "outreach_locations|area, name|area:str? include_inactive:bool=False",
    "*",
    (("unless", "active = 1", "include_inactive"), ("text", "area", "area", "area", 120)),
)


def get_location(store: Store, location_id: int) -> Record:
    conn = store.conn
    location = helpers.fetch_dict(conn, "outreach_locations", location_id)
    location["visits"] = helpers.select_rows(
        conn,
        "outreach_visits WHERE location_id = ? ORDER BY starts_at DESC LIMIT 20",
        (location_id,),
    )
    stats = conn.execute(
        "SELECT COUNT(*) AS visits,"
        " SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,"
        " COALESCE(SUM(actual_attendance), 0) AS attendance,"
        " COALESCE(SUM(mileage_km), 0) AS mileage_km"
        " FROM outreach_visits WHERE location_id = ?",
        (location_id,),
    ).fetchone()
    location["stats"] = dict(stats)
    return location


def deactivate_location(store: Store, actor: str, location_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        location = helpers.get_row(conn, "outreach_locations", location_id)
        if not location["active"]:
            raise StateError(f"outreach location {location_id} is already inactive")
        open_visits = conn.execute(
            "SELECT COUNT(*) FROM outreach_visits WHERE location_id = ?"
            " AND status IN ('planned', 'confirmed')",
            (location_id,),
        ).fetchone()[0]
        if open_visits:
            raise RuleError(
                f"location {location_id} has {open_visits} open visit(s);"
                " complete or cancel them first"
            )
        helpers.update_fields(conn, "outreach_locations", location_id, "active", (0,))
        return audit_row(
            conn, actor, "outreach.location_deactivate", "outreach_locations", location_id
        )


def _check_visit_conflicts(
    conn: Conn,
    *,
    location_id: int,
    starts: Any,
    ends: Any,
    vehicle: str,
    staff_ids: list[int],
    exclude_visit: int | None = None,
    session_id: int | None = None,
) -> None:
    rows = helpers.overlapping_rows(
        conn.execute(
            "SELECT * FROM outreach_visits WHERE status IN ('planned', 'confirmed')"
        ).fetchall(),
        starts,
        ends,
    )
    for row in rows:
        if exclude_visit is not None and row["id"] == exclude_visit:
            continue
        if row["location_id"] == location_id:
            raise RuleError(
                f"location {location_id} already has visit {row['id']} overlapping this time"
            )
        if vehicle and row["vehicle"] and row["vehicle"].lower() == vehicle.lower():
            raise RuleError(f"vehicle '{vehicle}' is already booked for visit {row['id']}")
        for staff_id in staff_ids:
            if staff_id in (row["lead_staff_id"], row["driver_staff_id"]):
                raise RuleError(f"staff {staff_id} is already on visit {row['id']} at this time")
    for staff_id in staff_ids:
        check_staff_free(conn, staff_id, starts, ends, exclude_session=session_id)


def schedule_visit(
    store: Store,
    actor: str,
    *,
    location_id: int,
    title: str,
    starts_at: object,
    ends_at: object,
    max_visit_hours: int,
    session_id: int | None = None,
    lead_staff_id: int | None = None,
    driver_staff_id: int | None = None,
    vehicle: str = "",
    travel_minutes: int = 0,
    expected_attendance: int = 0,
    equipment: str = "",
    note: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    starts = validation.parse_datetime(starts_at, "starts_at")
    ends = validation.parse_datetime(ends_at, "ends_at")
    if ends <= starts:
        raise ValidationError("ends_at must be after starts_at")
    max_visit_hours = validation.require_int(max_visit_hours, "max_visit_hours", 1, 8760)
    if ends - starts > timedelta(hours=max_visit_hours):
        raise ValidationError(
            f"visit exceeds the clinic's own max_visit_hours limit of {max_visit_hours} hours"
        )
    travel_minutes = validation.require_int(
        travel_minutes, "travel_minutes", minimum=0, maximum=720
    )
    expected_attendance = validation.require_int(
        expected_attendance, "expected_attendance", 0, 1000
    )
    vehicle = validation.optional_text(vehicle, "vehicle", max_len=120)
    staff_ids = [s for s in (lead_staff_id, driver_staff_id) if s is not None]
    with store.write() as conn:
        location = helpers.get_row(conn, "outreach_locations", location_id)
        if not location["active"]:
            raise RuleError(f"outreach location {location_id} is inactive")
        if location["capacity"] and expected_attendance > location["capacity"]:
            raise RuleError(
                f"expected attendance {expected_attendance} exceeds venue"
                f" capacity {location['capacity']}"
            )
        for staff_id in staff_ids:
            staff = helpers.get_row(conn, "staff", staff_id)
            if not staff["active"]:
                raise RuleError(f"staff {staff_id} is inactive")
        if session_id is not None:
            session = helpers.get_row(conn, "clinic_sessions", session_id)
            if session["status"] != "scheduled":
                raise StateError(f"session {session_id} is {session['status']}")
            linked = conn.execute(
                "SELECT id FROM outreach_visits WHERE session_id = ?"
                " AND status IN ('planned', 'confirmed')",
                (session_id,),
            ).fetchone()
            if linked:
                raise RuleError(f"session {session_id} already linked to visit {linked['id']}")
        _check_visit_conflicts(
            conn,
            location_id=location_id,
            starts=starts,
            ends=ends,
            vehicle=vehicle,
            staff_ids=staff_ids,
            session_id=session_id,
        )
        return helpers.insert_row(
            conn,
            actor,
            "outreach_visits",
            "outreach.visit_schedule",
            "location_id session_id title starts_at ends_at lead_staff_id "
            "driver_staff_id vehicle travel_minutes expected_attendance equipment "
            "note",
            (
                location_id,
                session_id,
                title,
                starts,
                ends,
                lead_staff_id,
                driver_staff_id,
                vehicle,
                travel_minutes,
                expected_attendance,
                validation.optional_text(equipment, "equipment", max_len=500),
                validation.optional_text(note, "note"),
            ),
            audit_detail=title,
        )


list_visits = listing.row_lister(
    "outreach_visits v JOIN outreach_locations l ON l.id = v.location_id|v.starts_at|"
    "status:str? location_id:int? since:object until:object",
    "v.*, l.name AS location_name, l.area AS area",
    (
        ("choice", "v.status", "status", validation.OUTREACH_VISIT_STATUSES, "status"),
        ("eq", "v.location_id", "location_id"),
        ("clause_date", "v.starts_at >= ?", "since", "since"),
        ("clause_date_next", "v.starts_at < ?", "until", "until"),
    ),
)


def transition_visit(
    store: Store,
    actor: str,
    visit_id: int,
    *,
    to_status: str,
    actual_attendance: int | None = None,
    mileage_km: int | None = None,
    reason: str = "",
) -> Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", validation.OUTREACH_VISIT_STATUSES
    )
    allowed = {
        "planned": {"confirmed", "cancelled"},
        "confirmed": {"completed", "cancelled"},
        "completed": set(),
        "cancelled": set(),
    }
    with store.write() as conn:
        visit = helpers.get_row(conn, "outreach_visits", visit_id)
        if to_status not in allowed[visit["status"]]:
            raise StateError(f"visit {visit_id} cannot move {visit['status']} -> {to_status}")
        if to_status == "cancelled":
            reason = validation.require_text(reason, "reason")
            helpers.update_fields(
                conn, "outreach_visits", visit_id, "status cancel_reason", ("cancelled", reason)
            )
        elif to_status == "completed":
            if actual_attendance is None:
                raise ValidationError("actual_attendance is required to complete a visit")
            actual_attendance = validation.require_int(
                actual_attendance, "actual_attendance", 0, 5000
            )
            if mileage_km is not None:
                mileage_km = validation.require_int(
                    mileage_km, "mileage_km", minimum=0, maximum=100000
                )
            helpers.update_fields(
                conn,
                "outreach_visits",
                visit_id,
                "status actual_attendance mileage_km",
                ("completed", actual_attendance, mileage_km),
            )
        else:
            helpers.update_fields(conn, "outreach_visits", visit_id, "status", (to_status,))
        return audit_row(
            conn, actor, "outreach.visit_transition", "outreach_visits", visit_id, to_status
        )


def update_location(
    store: Store,
    actor: str,
    location_id: int,
    *,
    capacity: int | None = None,
    contact_name: OptText = None,
    contact: OptText = None,
    area: OptText = None,
    step_free: bool | None = None,
    hearing_loop: bool | None = None,
    note: OptText = None,
) -> Record:
    actor = helpers.require_actor(actor)
    updates: Record = {}
    if capacity is not None:
        updates["capacity"] = validation.require_int(capacity, "capacity", minimum=0, maximum=1000)
    if contact_name is not None:
        updates["contact_name"] = validation.optional_text(
            contact_name, "contact_name", max_len=200
        )
    if contact is not None:
        updates["contact"] = validation.optional_text(contact, "contact", max_len=200)
    if area is not None:
        updates["area"] = validation.optional_text(area, "area", max_len=120)
    if step_free is not None:
        updates["step_free"] = _bool(step_free, "step_free")
    if hearing_loop is not None:
        updates["hearing_loop"] = _bool(hearing_loop, "hearing_loop")
    if note is not None:
        updates["note"] = validation.optional_text(note, "note")
    validation.require_present(updates, "nothing to update")
    with store.write() as conn:
        helpers.get_row(conn, "outreach_locations", location_id)
        assignments = ", ".join(f"{column} = ?" for column in updates)
        conn.execute(
            f"UPDATE outreach_locations SET {assignments}, updated_at = ? WHERE id = ?",
            (*updates.values(), helpers.now_iso(), location_id),
        )
        helpers.audit(
            conn,
            actor,
            "outreach.location_update",
            "outreach_locations",
            location_id,
            ",".join(sorted(updates)),
        )
        return helpers.fetch_dict(conn, "outreach_locations", location_id)


# Reporting/rota live in outreach_reports; re-exported for one
# import surface. Imported last to avoid a cycle.

from .outreach_reports import (  # noqa: E402, I001
    outreach_report as outreach_report,
    schedule_visit_series as schedule_visit_series,
)
