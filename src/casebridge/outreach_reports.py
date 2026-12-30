"""Outreach reporting and rota series.

Split from outreach.py: locations/visits live there, the coverage
report and regular rota scheduling live here.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Record
from .errors import RuleError
from .outreach import schedule_visit
from .store import Store


def _outreach_report_body(store: Store, day: date) -> Record:
    conn = store.conn
    by_status = helpers.group_counts(conn, "status", "outreach_visits")
    upcoming = helpers.query_dicts(
        conn,
        "SELECT v.id, v.title, v.starts_at, v.status, l.name AS location_name"
        " FROM outreach_visits v JOIN outreach_locations l ON l.id = v.location_id"
        " WHERE v.status IN ('planned', 'confirmed') AND v.starts_at >= ?"
        " ORDER BY v.starts_at LIMIT 20",
        (day.isoformat(),),
    )
    overdue = helpers.query_dicts(
        conn,
        "SELECT v.id, v.title, v.starts_at, v.status, l.name AS location_name"
        " FROM outreach_visits v JOIN outreach_locations l ON l.id = v.location_id"
        " WHERE v.status IN ('planned', 'confirmed') AND v.ends_at < ?"
        " ORDER BY v.starts_at",
        (day.isoformat(),),
    )
    by_area = helpers.query_dicts(
        conn,
        "SELECT l.area AS area, COUNT(v.id) AS visits,"
        " COALESCE(SUM(v.actual_attendance), 0) AS attendance,"
        " COALESCE(SUM(v.mileage_km), 0) AS mileage_km"
        " FROM outreach_locations l LEFT JOIN outreach_visits v ON v.location_id = l.id"
        " GROUP BY l.area ORDER BY l.area",
    )
    unvisited = helpers.query_dicts(
        conn,
        "SELECT l.id, l.name, l.area FROM outreach_locations l WHERE l.active = 1"
        " AND NOT EXISTS (SELECT 1 FROM outreach_visits v WHERE v.location_id = l.id"
        " AND v.status = 'completed' AND v.starts_at >= ?)"
        " ORDER BY l.area, l.name",
        ((day - timedelta(days=90)).isoformat(),),
    )
    return helpers.report_dict(
        day,
        active_locations=helpers.row_count(conn, "outreach_locations WHERE active = 1"),
        visits_by_status=by_status,
        upcoming=upcoming,
        overdue_open=overdue,
        by_area=by_area,
        not_visited_90d=unvisited,
    )


outreach_report = listing.report_maker(_outreach_report_body)


def schedule_visit_series(
    store: Store,
    actor: str,
    *,
    location_id: int,
    title: str,
    first_starts_at: object,
    duration_minutes: int,
    occurrences: int,
    max_visit_hours: int,
    interval_days: int = 7,
    lead_staff_id: int | None = None,
    driver_staff_id: int | None = None,
    vehicle: str = "",
    travel_minutes: int = 0,
    expected_attendance: int = 0,
    equipment: str = "",
) -> Record:
    """Schedule a regular mobile-clinic rota at one venue.

    Occurrences that clash (venue, vehicle, or staff) are skipped
    and reported so one busy week does not lose the whole rota.
    """
    max_visit_hours = validation.require_int(max_visit_hours, "max_visit_hours", 1, 8760)
    actor, duration_minutes = helpers.actor_int(
        actor, duration_minutes, "duration_minutes", 15, max_visit_hours * 60
    )
    occurrences, interval_days = helpers.int_pair(
        occurrences, "occurrences", 1, 52, interval_days, "interval_days", 1, 90
    )
    first = validation.parse_datetime(first_starts_at, "first_starts_at")
    created: list[int] = []
    skipped: list[Record] = []
    for index in range(occurrences):
        starts = first + timedelta(days=index * interval_days)
        ends = starts + timedelta(minutes=duration_minutes)
        try:
            visit = schedule_visit(
                store,
                actor,
                location_id=location_id,
                title=title,
                starts_at=starts.isoformat(),
                ends_at=ends.isoformat(),
                max_visit_hours=max_visit_hours,
                lead_staff_id=lead_staff_id,
                driver_staff_id=driver_staff_id,
                vehicle=vehicle,
                travel_minutes=travel_minutes,
                expected_attendance=expected_attendance,
                equipment=equipment,
            )
        except RuleError as exc:
            skipped.append({"starts_at": starts.isoformat(), "reason": exc.message})
        else:
            created.append(int(visit["id"]))
    return {"created_visit_ids": created, "created": len(created), "skipped": skipped}
