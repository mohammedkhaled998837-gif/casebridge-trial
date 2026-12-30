"""Aggregated operational reports. SQL does the counting."""

import csv
import io
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import entries, helpers, settings, validation
from .errors import ValidationError
from .store import Store


def _counts(store: Store, sql: str, params: tuple[Any, ...] = ()) -> entries.Counts:
    return {str(r[0]): int(r[1]) for r in store.conn.execute(sql, params).fetchall()}


def summary(store: Store, *, today: object = None, clinic_timezone: str = "") -> entries.Record:
    settings.clinic_zone(clinic_timezone)
    day = (
        validation.parse_date(today, "today")
        if today is not None
        else settings.clinic_today(clinic_timezone)
    )
    return helpers.report_dict(
        day,
        intakes_by_status=_counts(store, "SELECT status, COUNT(*) FROM intakes GROUP BY status"),
        intakes_by_issue=_counts(
            store, "SELECT issue_area, COUNT(*) FROM intakes GROUP BY issue_area"
        ),
        matters_by_status=_counts(store, "SELECT status, COUNT(*) FROM matters GROUP BY status"),
        matters_by_issue=_counts(
            store, "SELECT issue_area, COUNT(*) FROM matters GROUP BY issue_area"
        ),
        deadlines_pending=store.conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE status = 'pending'"
        ).fetchone()[0],
        deadlines_overdue=store.conn.execute(
            "SELECT COUNT(*) FROM deadlines WHERE status = 'pending' AND due_on < ?",
            (day.isoformat(),),
        ).fetchone()[0],
        appointments_scheduled=store.conn.execute(
            "SELECT COUNT(*) FROM appointments WHERE status = 'scheduled'"
        ).fetchone()[0],
        referrals_open=store.conn.execute(
            "SELECT COUNT(*) FROM referrals WHERE status IN ('sent', 'accepted')"
        ).fetchone()[0],
        documents_outstanding=store.conn.execute(
            "SELECT COUNT(*) FROM documents d JOIN matters m ON m.id = d.matter_id"
            " WHERE m.status != 'closed' AND d.required = 1"
            " AND d.status IN ('needed', 'received')"
        ).fetchone()[0],
    )


def caseload(store: Store) -> list[entries.Record]:
    rows = store.conn.execute(
        "SELECT s.id, s.name, s.role, s.capacity, s.active,"
        " SUM(CASE WHEN m.status != 'closed' THEN 1 ELSE 0 END) AS open_matters,"
        " SUM(CASE WHEN m.status = 'closed' THEN 1 ELSE 0 END) AS closed_matters"
        " FROM staff s LEFT JOIN matters m ON m.lead_staff_id = s.id"
        " GROUP BY s.id ORDER BY s.active DESC, s.name, s.id"
    ).fetchall()
    result = []
    for row in rows:
        open_matters = int(row["open_matters"] or 0)
        result.append(
            {
                "staff_id": row["id"],
                "name": row["name"],
                "role": row["role"],
                "capacity": row["capacity"],
                "active": bool(row["active"]),
                "open_matters": open_matters,
                "closed_matters": int(row["closed_matters"] or 0),
                "utilisation_percent": round(100 * open_matters / row["capacity"], 1),
            }
        )
    return result


def deadline_report(
    store: Store, *, today: object = None, within_days: int, clinic_timezone: str = ""
) -> entries.Record:
    settings.clinic_zone(clinic_timezone)
    day = (
        validation.parse_date(today, "today")
        if today is not None
        else settings.clinic_today(clinic_timezone)
    )
    within_days = validation.require_int(within_days, "within_days", minimum=0, maximum=365)
    horizon = day + timedelta(days=within_days)
    rows = store.conn.execute(
        "SELECT d.id, d.matter_id, d.title, d.kind, d.due_on, d.owner_id,"
        " m.title AS matter_title FROM deadlines d"
        " JOIN matters m ON m.id = d.matter_id"
        " WHERE d.status = 'pending' AND d.due_on <= ? ORDER BY d.due_on, d.id",
        (horizon.isoformat(),),
    ).fetchall()
    overdue: list[entries.Record] = []
    upcoming: list[entries.Record] = []
    for row in rows:
        entry = dict(row)
        entry["days_until_due"] = (date.fromisoformat(row["due_on"]) - day).days
        (overdue if entry["days_until_due"] < 0 else upcoming).append(entry)
    return helpers.report_dict(day, within_days=within_days, overdue=overdue, upcoming=upcoming)


def intake_funnel(store: Store, *, since: object = None, until: object = None) -> entries.Record:
    if since is not None and until is not None:
        since_day = validation.parse_date(since, "since")
        until_day = validation.parse_date(until, "until")
        if until_day < since_day:
            raise ValidationError("until cannot be before since")
    clauses, params = [], []
    if since is not None:
        clauses.append("received_on >= ?")
        params.append(validation.parse_date(since, "since").isoformat())
    if until is not None:
        clauses.append("received_on <= ?")
        params.append(validation.parse_date(until, "until").isoformat())
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    by_status = _counts(
        store, f"SELECT status, COUNT(*) FROM intakes{where} GROUP BY status", tuple(params)
    )
    by_eligibility = _counts(
        store,
        f"SELECT eligibility, COUNT(*) FROM intakes{where} GROUP BY eligibility",
        tuple(params),
    )
    total = sum(by_status.values())
    accepted = by_status.get("accepted", 0)
    return {
        "total": total,
        "by_status": by_status,
        "by_eligibility": by_eligibility,
        "acceptance_percent": round(100 * accepted / total, 1) if total else 0.0,
    }


def interpreter_usage(store: Store) -> list[entries.Record]:
    rows = store.conn.execute(
        "SELECT i.id, i.name, i.languages,"
        " SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) AS completed,"
        " SUM(CASE WHEN a.status = 'scheduled' THEN 1 ELSE 0 END) AS scheduled,"
        " SUM(CASE WHEN a.status = 'no_show' THEN 1 ELSE 0 END) AS no_shows"
        " FROM interpreters i LEFT JOIN appointments a ON a.interpreter_id = i.id"
        " GROUP BY i.id ORDER BY i.name, i.id"
    ).fetchall()
    return [
        {
            "interpreter_id": r["id"],
            "name": r["name"],
            "languages": r["languages"],
            "completed": int(r["completed"] or 0),
            "scheduled": int(r["scheduled"] or 0),
            "no_shows": int(r["no_shows"] or 0),
        }
        for r in rows
    ]


def referral_aging(
    store: Store, *, today: object = None, clinic_timezone: str = ""
) -> list[entries.Record]:
    settings.clinic_zone(clinic_timezone)
    day = (
        validation.parse_date(today, "today")
        if today is not None
        else settings.clinic_today(clinic_timezone)
    )
    rows = store.conn.execute(
        "SELECT * FROM referrals WHERE status IN ('sent', 'accepted') ORDER BY sent_on, id"
    ).fetchall()
    result = []
    for row in rows:
        entry = dict(row)
        entry["days_open"] = (day - date.fromisoformat(row["sent_on"])).days
        entry["follow_up_due"] = bool(
            row["follow_up_on"] and row["follow_up_on"] <= day.isoformat()
        )
        result.append(entry)
    return result


def _suppressed(counts: entries.Counts, threshold: int) -> entries.Record:
    """Small-cell suppression: counts below the threshold are hidden.

    Funders get the shape of the work without cells so small that a
    person could be identified by elimination.
    """
    return {
        key: ({"count": None, "suppressed": True} if 0 < value < threshold else {"count": value})
        for key, value in sorted(counts.items())
    }


def funder_report(
    store: Store,
    *,
    since: object = None,
    until: object = None,
    small_cell_threshold: int,
    clinic_timezone: str = "",
) -> entries.Record:
    """Anonymised aggregate outcomes for funder reporting.

    Counts only: no names, no record ids, no free text. Cells with
    fewer than ``small_cell_threshold`` records are suppressed.
    Period filters apply to each record's own date (intake received,
    matter opened/closed, appointment/session start, referral sent).
    Appointment starts are instants: the period covers clinic days
    from clinic midnight to clinic midnight, so an appointment at
    00:30 clinic time counts on that clinic day, not its UTC day.
    """
    threshold = validation.require_int(
        small_cell_threshold, "small_cell_threshold", minimum=1, maximum=100
    )
    settings.clinic_zone(clinic_timezone)
    since_date = validation.parse_date(since, "since") if since is not None else None
    until_date = validation.parse_date(until, "until") if until is not None else None
    if since_date and until_date and until_date < since_date:
        raise ValidationError("until cannot be before since")

    def period(column: str) -> tuple[str, list[Any]]:
        clauses, params = [], []
        if since_date:
            clauses.append(f"{column} >= ?")
            params.append(since_date.isoformat())
        if until_date:
            clauses.append(f"{column} <= ?")
            params.append(until_date.isoformat())
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def grouped(table_sql: str, column: str, date_column: str) -> entries.Counts:
        where, params = period(date_column)
        return _counts(
            store,
            f"SELECT {column}, COUNT(*) FROM {table_sql}{where} GROUP BY {column}",
            tuple(params),
        )

    intakes_where, intakes_params = period("received_on")
    closed_where, closed_params = period("closed_on")
    closed_rows = store.conn.execute(
        "SELECT opened_on, closed_on, outcome_code, issue_area FROM matters"
        + (closed_where + " AND " if closed_where else " WHERE ")
        + "status = 'closed'",
        closed_params,
    ).fetchall()
    durations = sorted(
        (date.fromisoformat(r["closed_on"]) - date.fromisoformat(r["opened_on"])).days
        for r in closed_rows
    )
    median_days = None
    if durations:
        middle = len(durations) // 2
        median_days = (
            durations[middle]
            if len(durations) % 2
            else round((durations[middle - 1] + durations[middle]) / 2, 1)
        )
    outcomes: entries.Counts = {}
    outcomes_by_issue: dict[str, dict[str, int]] = {}
    for row in closed_rows:
        key = row["outcome_code"] or "unrecorded"
        outcomes[key] = outcomes.get(key, 0) + 1
        per_issue = outcomes_by_issue.setdefault(row["issue_area"], {})
        per_issue[key] = per_issue.get(key, 0) + 1
    intakes_total = int(
        store.conn.execute(
            f"SELECT COUNT(*) FROM intakes{intakes_where}", intakes_params
        ).fetchone()[0]
    )

    appointments_by_status: entries.Counts = {}
    for row in store.conn.execute("SELECT status, starts_at FROM appointments").fetchall():
        if settings.in_clinic_period(row["starts_at"], since_date, until_date, clinic_timezone):
            key = str(row["status"])
            appointments_by_status[key] = appointments_by_status.get(key, 0) + 1

    # Totals/median obey the same small-cell rule: an exact total of 1
    # reveals the single suppressed cell it sums.
    def _total(value: int) -> int | None:
        return None if 0 < value < threshold else value

    return {
        "period": {
            "since": entries.iso_or_none(since_date),
            "until": entries.iso_or_none(until_date),
        },
        "small_cell_threshold": threshold,
        "anonymised": True,
        "intakes_total": _total(intakes_total),
        "intakes_total_suppressed": _total(intakes_total) is None,
        "intakes_by_issue": _suppressed(grouped("intakes", "issue_area", "received_on"), threshold),
        "intakes_by_status": _suppressed(grouped("intakes", "status", "received_on"), threshold),
        "intakes_by_eligibility": _suppressed(
            grouped("intakes", "eligibility", "received_on"), threshold
        ),
        "intakes_by_language": _suppressed(
            grouped(
                "intakes JOIN persons ON persons.id = intakes.person_id",
                "persons.language",
                "intakes.received_on",
            ),
            threshold,
        ),
        "matters_opened_by_issue": _suppressed(
            grouped("matters", "issue_area", "opened_on"), threshold
        ),
        "matters_closed_total": _total(len(closed_rows)),
        "matters_closed_total_suppressed": _total(len(closed_rows)) is None,
        "matters_closed_by_outcome": _suppressed(outcomes, threshold),
        "matters_closed_by_issue_and_outcome": {
            issue: _suppressed(per_issue, threshold)
            for issue, per_issue in sorted(outcomes_by_issue.items())
        },
        "median_days_to_close": (median_days if len(closed_rows) >= threshold else None),
        "median_days_to_close_suppressed": bool(closed_rows) and len(closed_rows) < threshold,
        "appointments_by_status": _suppressed(appointments_by_status, threshold),
        "session_bookings_by_status": _suppressed(
            grouped("session_bookings", "status", "booked_on"), threshold
        ),
        "referrals_by_status": _suppressed(grouped("referrals", "status", "sent_on"), threshold),
        "waitlist_by_status": _suppressed(
            grouped("waitlist_entries", "status", "enqueued_on"), threshold
        ),
    }


def funder_report_csv(report: entries.Record) -> str:
    """Flatten a funder report to CSV rows (section, key, count).

    Suppressed cells export an empty count with ``suppressed=yes`` so
    the suppression survives into spreadsheets.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["section", "key", "count", "suppressed"])
    writer.writerow(["period", "since", report["period"]["since"] or "", ""])
    writer.writerow(["period", "until", report["period"]["until"] or "", ""])
    for key in ("intakes_total", "matters_closed_total", "median_days_to_close"):
        value = report[key]
        writer.writerow(
            [
                "totals",
                key,
                "" if value is None else value,
                "yes" if report.get(f"{key}_suppressed") else "",
            ]
        )
    for section, values in report.items():
        if not isinstance(values, dict) or section == "period":
            continue
        for key, cell in values.items():
            if isinstance(cell, dict) and "count" in cell:
                writer.writerow(
                    [
                        section,
                        key,
                        "" if cell["count"] is None else cell["count"],
                        "yes" if cell.get("suppressed") else "",
                    ]
                )
            elif isinstance(cell, dict):
                for sub_key, sub_cell in cell.items():
                    writer.writerow(
                        [
                            section,
                            f"{key}:{sub_key}",
                            "" if sub_cell["count"] is None else sub_cell["count"],
                            "yes" if sub_cell.get("suppressed") else "",
                        ]
                    )
    return buffer.getvalue()


def write_funder_csv(
    store: Store,
    path: str | Path,
    *,
    since: object = None,
    until: object = None,
    small_cell_threshold: int,
    clinic_timezone: str = "",
) -> entries.Record:
    report = funder_report(
        store,
        since=since,
        until=until,
        small_cell_threshold=small_cell_threshold,
        clinic_timezone=clinic_timezone,
    )
    target = Path(path)
    fd = helpers.open_private_file(target)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write(funder_report_csv(report))
    return {"path": str(target), "period": report["period"]}


def outcome_report(store: Store) -> entries.Record:
    """Closed-matter outcomes by code and issue (internal, unsuppressed)."""
    rows = store.conn.execute(
        "SELECT issue_area, outcome_code, COUNT(*) AS n FROM matters"
        " WHERE status = 'closed' GROUP BY issue_area, outcome_code"
        " ORDER BY issue_area, outcome_code"
    ).fetchall()
    by_outcome: entries.Counts = {}
    by_issue: dict[str, dict[str, int]] = {}
    unrecorded = 0
    for row in rows:
        code = row["outcome_code"] or "unrecorded"
        by_outcome[code] = by_outcome.get(code, 0) + int(row["n"])
        by_issue.setdefault(row["issue_area"], {})[code] = int(row["n"])
        if code == "unrecorded":
            unrecorded += int(row["n"])
    open_matters = helpers.row_count(store.conn, "matters WHERE status != 'closed'")
    return {
        "closed_total": sum(by_outcome.values()),
        "open_total": open_matters,
        "by_outcome": by_outcome,
        "by_issue": by_issue,
        "unrecorded_outcomes": unrecorded,
    }


def interpreter_hours(store: Store) -> list[entries.Record]:
    """Booked interpreter time across appointments and clinic sessions.

    Counts scheduled/completed appointments and scheduled/completed
    sessions the interpreter is assigned to, so coordinators can see
    load before assigning more. Cancelled work is excluded. Covering
    two languages at one session is still one session's hours; the
    languages are listed beside the hours, not multiplied into them.
    """
    from datetime import datetime

    interpreters = store.conn.execute(
        "SELECT id, name, languages FROM interpreters ORDER BY name, id"
    ).fetchall()
    result = []
    for interpreter in interpreters:
        appointment_rows = store.conn.execute(
            "SELECT starts_at, ends_at, status FROM appointments"
            " WHERE interpreter_id = ? AND status IN ('scheduled', 'completed')",
            (interpreter["id"],),
        ).fetchall()
        session_rows = store.conn.execute(
            "SELECT s.id AS session_id, s.starts_at, s.ends_at, si.language"
            " FROM session_interpreters si"
            " JOIN clinic_sessions s ON s.id = si.session_id"
            " WHERE si.interpreter_id = ? AND s.status IN ('scheduled', 'completed')",
            (interpreter["id"],),
        ).fetchall()
        # One row per language covered, but the session itself is worked
        # once: count and time each distinct session a single time.
        distinct_sessions = {r["session_id"]: r for r in session_rows}.values()

        def hours(rows: Any) -> float:
            total = sum(
                (
                    datetime.fromisoformat(r["ends_at"]) - datetime.fromisoformat(r["starts_at"])
                ).total_seconds()
                for r in rows
            )
            return round(total / 3600, 2)

        result.append(
            {
                "interpreter_id": interpreter["id"],
                "name": interpreter["name"],
                "languages": interpreter["languages"],
                "appointment_count": len(appointment_rows),
                "appointment_hours": hours(appointment_rows),
                "session_count": len(distinct_sessions),
                "session_hours": hours(distinct_sessions),
                "total_hours": round(hours(appointment_rows) + hours(distinct_sessions), 2),
                "session_languages": sorted({r["language"] for r in session_rows}),
            }
        )
    return result
