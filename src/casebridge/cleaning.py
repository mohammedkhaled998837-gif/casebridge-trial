"""Cleaning schedules, visits and issues for clinic premises.

Operations only. A schedule states frequency, optional weekday and
expected minutes for a premises, optionally under a supplier. A
visit is scheduled once per schedule per day and then completed
(with actual minutes and a quality outcome), missed or cancelled;
a completed visit cannot be rewritten. Issues are reported against
a premises or schedule and resolved with a stated resolution.
Cleaner names, areas and issue/resolution detail never export or
appear in reports; completion and quality rates are derived.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError, ValidationError
from .store import Store

FREQUENCIES = ("daily", "weekly", "fortnightly", "monthly")
SCHEDULE_STATUSES = validation.ACTIVE_PAUSED_ENDED
VISIT_STATUSES = ("scheduled", "completed", "missed", "cancelled")
VISIT_OUTCOMES = ("completed", "missed", "cancelled")
QUALITIES = ("not_checked", "pass", "fail")
ISSUE_CATEGORIES = ("missed_area", "supplies", "damage", "access", "quality", "other")
SEVERITIES = validation.SEVERITIES_3
ISSUE_STATUSES = ("open", "resolved")


def _present_visit_as_of(visit: entries.Record, day: date) -> entries.Record:
    """The visit as it stood on ``day``, from its dated completion.

    A visit completed after the day was still only scheduled on
    that day, with no minutes or quality yet. Missed and cancelled
    outcomes carry no recorded day, so they keep their status; no
    day is invented for them.
    """
    if (
        visit["status"] == "completed"
        and visit["completed_on"]
        and str(visit["completed_on"]) > day.isoformat()
    ):
        visit["status"] = "scheduled"
        visit["completed_on"] = None
        visit["actual_minutes"] = None
        visit["quality"] = "not_checked"
    return visit


def _present_issue_as_of(issue: entries.Record, day: date) -> entries.Record:
    """The issue as it stood on ``day``: resolved later, open then."""
    if (
        issue["status"] == "resolved"
        and issue["resolved_on"]
        and str(issue["resolved_on"]) > day.isoformat()
    ):
        issue["status"] = "open"
        issue["resolved_on"] = None
    return issue


def schedule_detail(
    conn: entries.Conn, schedule_id: int, *, as_of: object = None
) -> entries.Record:
    schedule = helpers.row_dict(helpers.get_row(conn, "cleaning_schedules", schedule_id))
    day = validation.parse_date(as_of, "as_of") if as_of is not None else None
    rows = conn.execute(
        "SELECT status, quality, scheduled_on, completed_on, actual_minutes"
        " FROM cleaning_visits WHERE schedule_id = ?",
        (schedule_id,),
    ).fetchall()
    visits = [dict(row) for row in rows]
    if day is not None:
        visits = [
            _present_visit_as_of(visit, day)
            for visit in visits
            if str(visit["scheduled_on"]) <= day.isoformat()
        ]
    schedule["visits"] = len(visits)
    schedule["completed_visits"] = helpers.status_count(visits, "completed")
    schedule["missed_visits"] = helpers.status_count(visits, "missed")
    return schedule


def add_schedule(
    store: Store,
    actor: str,
    *,
    code: str,
    starts_on: object,
    frequency: str = "weekly",
    weekday: int | None = None,
    premises_id: int | None = None,
    supplier_id: int | None = None,
    areas: str = "",
    expected_minutes: int = 60,
    ends_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    frequency, starts = helpers.choice_date(
        frequency, "frequency", FREQUENCIES, starts_on, "starts_on"
    )
    ends = validation.parse_date(ends_on, "ends_on") if ends_on is not None else None
    if ends is not None and ends < starts:
        raise ValidationError("ends_on cannot be before starts_on")
    if weekday is not None:
        weekday = validation.require_int(weekday, "weekday", minimum=0, maximum=6)
        if frequency == "daily":
            raise ValidationError("a daily schedule has no single weekday")
    expected_minutes = validation.require_int(
        expected_minutes, "expected_minutes", minimum=1, maximum=1440
    )
    areas = validation.optional_text(areas, "areas", max_len=500)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        helpers.check_ref(conn, "suppliers", supplier_id)
        if conn.execute("SELECT id FROM cleaning_schedules WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"cleaning schedule {code} already exists")
        schedule_id = helpers.insert_audited(
            conn,
            actor,
            "cleaning_schedules",
            "cleaning.schedule_add",
            code=code,
            premises_id=premises_id,
            supplier_id=supplier_id,
            frequency=frequency,
            weekday=weekday,
            areas=areas,
            expected_minutes=expected_minutes,
            starts_on=starts.isoformat(),
            ends_on=entries.iso_or_none(ends),
            note=note,
            audit_detail=code,
        )
        return schedule_detail(conn, schedule_id)


def set_schedule_status(
    store: Store, actor: str, schedule_id: int, *, status: str, note: str = ""
) -> entries.Record:
    actor, status, note = helpers.actor_choice_note(
        actor, status, "status", SCHEDULE_STATUSES, note, note_max_len=500
    )
    with store.write() as conn:
        schedule = helpers.get_row(conn, "cleaning_schedules", schedule_id)
        helpers.require_status(
            schedule, "!ended", StateError, f"cleaning schedule {schedule_id} has ended"
        )
        if schedule["status"] == status:
            raise StateError(f"cleaning schedule {schedule_id} is already {status}")
        helpers.update_audited(
            conn,
            actor,
            "cleaning_schedules",
            schedule_id,
            f"cleaning.schedule_{status}",
            status=status,
            note=note or schedule["note"],
        )
        return schedule_detail(conn, schedule_id)


def list_schedules(
    store: Store, *, status: str | None = None, premises_id: int | None = None, as_of: object = None
) -> list[entries.Record]:
    """Schedules in code order; with ``as_of``, those started by then.

    Schedule status changes carry no recorded day, so a schedule
    paused or ended later keeps its current status in a past-day
    list; no day is invented for the change.
    """
    if status is not None:
        status = validation.require_choice(status, "status", SCHEDULE_STATUSES)
    helpers.check_ref(store.conn, "premises", premises_id)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else None
    rows = store.conn.execute(
        "SELECT id, status, premises_id, starts_on FROM cleaning_schedules ORDER BY code, id"
    ).fetchall()
    schedules = []
    for row in rows:
        if status is not None and row["status"] != status:
            continue
        if premises_id is not None and row["premises_id"] != premises_id:
            continue
        if day is not None and str(row["starts_on"]) > day.isoformat():
            continue
        schedules.append(schedule_detail(store.conn, int(row["id"]), as_of=day))
    return schedules


def schedule_visit(
    store: Store,
    actor: str,
    schedule_id: int,
    *,
    scheduled_on: object,
    cleaner_name: str = "",
    note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_date(actor, scheduled_on, "scheduled_on")
    cleaner_name = validation.optional_text(cleaner_name, "cleaner_name", max_len=200)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        schedule = helpers.get_row(conn, "cleaning_schedules", schedule_id)
        helpers.require_status(
            schedule, "active", StateError, f"cleaning schedule {schedule_id} is not active"
        )
        if day.isoformat() < str(schedule["starts_on"]):
            raise ValidationError("scheduled_on cannot be before the schedule starts")
        if schedule["ends_on"] and day.isoformat() > str(schedule["ends_on"]):
            raise ValidationError("scheduled_on cannot be after the schedule ends")
        if schedule["weekday"] is not None and day.weekday() != int(schedule["weekday"]):
            raise ValidationError("scheduled_on does not fall on the schedule weekday")
        if conn.execute(
            "SELECT id FROM cleaning_visits WHERE schedule_id = ? AND scheduled_on = ?",
            (schedule_id, day.isoformat()),
        ).fetchone():
            raise RuleError("a cleaning visit already exists for that schedule and day")
        return helpers.insert_row(
            conn,
            actor,
            "cleaning_visits",
            "cleaning.visit_schedule",
            schedule_id=schedule_id,
            scheduled_on=day.isoformat(),
            cleaner_name=cleaner_name,
            note=note,
        )


def record_visit_outcome(
    store: Store,
    actor: str,
    visit_id: int,
    *,
    outcome: str,
    completed_on: object = None,
    actual_minutes: int | None = None,
    quality: str = "not_checked",
    issue_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", VISIT_OUTCOMES)
    quality, issue_detail = helpers.choice_note(
        quality, "quality", QUALITIES, issue_detail, note_field="issue_detail"
    )
    note = validation.optional_text(note, "note")
    if outcome == "completed":
        if actual_minutes is None:
            raise ValidationError("a completed visit needs actual_minutes")
        actual_minutes = validation.require_int(
            actual_minutes, "actual_minutes", minimum=1, maximum=1440
        )
        if quality == "fail" and not issue_detail:
            raise ValidationError("a failed quality check must describe the issue")
    else:
        if actual_minutes is not None:
            raise ValidationError("only a completed visit has actual_minutes")
        if quality != "not_checked":
            raise ValidationError("only a completed visit has a quality outcome")
        if not issue_detail and outcome == "missed":
            raise ValidationError("a missed visit must record why")
    with store.write() as conn:
        visit = helpers.get_row(conn, "cleaning_visits", visit_id)
        helpers.require_status(
            visit,
            "scheduled",
            StateError,
            f"cleaning visit {visit_id} is already {visit['status']}",
        )
        done = None
        if outcome == "completed":
            done = (
                validation.parse_date(completed_on, "completed_on")
                if completed_on is not None
                else validation.parse_date(visit["scheduled_on"], "scheduled_on")
            )
            validation.require_not_future(done, "completed_on")
            if done.isoformat() < str(visit["scheduled_on"]):
                raise ValidationError("completed_on cannot be before scheduled_on")
        elif completed_on is not None:
            raise ValidationError("only a completed visit has completed_on")
        return helpers.update_row(
            conn,
            actor,
            "cleaning_visits",
            visit_id,
            f"cleaning.visit_{outcome}",
            status=outcome,
            completed_on=entries.iso_or_none(done),
            actual_minutes=actual_minutes,
            quality=quality,
            issue_detail=issue_detail,
            note=note or visit["note"],
        )


def list_visits(
    store: Store, *, status: str | None = None, schedule_id: int | None = None, as_of: object = None
) -> list[entries.Record]:
    """Visits in scheduled order; with ``as_of``, as they stood then.

    Only visits scheduled by the day are in a past-day list, each
    presented as of the day, and the status filter judges that
    presentation, not today's status.
    """
    if status is not None:
        status = validation.require_choice(status, "status", VISIT_STATUSES)
    helpers.check_ref(store.conn, "cleaning_schedules", schedule_id)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else None
    rows = store.conn.execute(
        "SELECT id, schedule_id, scheduled_on, status, completed_on,"
        " actual_minutes, quality FROM cleaning_visits ORDER BY scheduled_on, id"
    ).fetchall()
    visits = []
    for row in rows:
        visit = dict(row)
        if schedule_id is not None and visit["schedule_id"] != schedule_id:
            continue
        if day is not None:
            if str(visit["scheduled_on"]) > day.isoformat():
                continue
            visit = _present_visit_as_of(visit, day)
        if status is not None and visit["status"] != status:
            continue
        visits.append(visit)
    return visits


def report_issue(
    store: Store,
    actor: str,
    *,
    reported_by_staff_id: int,
    category: str = "missed_area",
    severity: str = "low",
    detail: str = "",
    reported_on: object = None,
    premises_id: int | None = None,
    schedule_id: int | None = None,
) -> entries.Record:
    actor, category = helpers.actor_choice(actor, category, "category", ISSUE_CATEGORIES)
    severity = validation.require_choice(severity, "severity", SEVERITIES)
    detail = validation.require_text(detail, "detail", max_len=1000)
    day = (
        validation.parse_date(reported_on, "reported_on")
        if reported_on is not None
        else date.today()
    )
    validation.require_not_future(day, "reported_on")
    if premises_id is None and schedule_id is None:
        raise ValidationError("a cleaning issue needs a premises or a schedule")
    with store.write() as conn:
        helpers.active_staff(conn, reported_by_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        if schedule_id is not None:
            schedule = helpers.get_row(conn, "cleaning_schedules", schedule_id)
            if premises_id is None:
                premises_id = schedule["premises_id"]
        return helpers.insert_row(
            conn,
            actor,
            "cleaning_issues",
            "cleaning.issue_report",
            premises_id=premises_id,
            schedule_id=schedule_id,
            reported_by_staff_id=reported_by_staff_id,
            reported_on=day.isoformat(),
            category=category,
            severity=severity,
            detail=detail,
            audit_detail=category,
        )


def resolve_issue(
    store: Store,
    actor: str,
    issue_id: int,
    *,
    resolved_by_staff_id: int,
    resolution: str,
    resolved_on: object = None,
) -> entries.Record:
    actor, resolution = helpers.actor_text(actor, resolution, "resolution", 1000)
    day = (
        validation.parse_date(resolved_on, "resolved_on")
        if resolved_on is not None
        else date.today()
    )
    validation.require_not_future(day, "resolved_on")
    with store.write() as conn:
        issue = helpers.get_row(conn, "cleaning_issues", issue_id)
        helpers.require_status(
            issue, "!resolved", StateError, f"cleaning issue {issue_id} is already resolved"
        )
        helpers.active_staff(conn, resolved_by_staff_id)
        if day.isoformat() < str(issue["reported_on"]):
            raise ValidationError("resolved_on cannot be before reported_on")
        conn.execute(
            "UPDATE cleaning_issues SET status = 'resolved', resolved_on = ?,"
            " resolved_by_staff_id = ?, resolution = ?, updated_at = ? WHERE id = ?",
            (day.isoformat(), resolved_by_staff_id, resolution, helpers.now_iso(), issue_id),
        )
        return audit_row(conn, actor, "cleaning.issue_resolve", "cleaning_issues", issue_id)


def list_issues(
    store: Store, *, status: str | None = None, severity: str | None = None, as_of: object = None
) -> list[entries.Record]:
    """Issues in reported order; with ``as_of``, as they stood then.

    Only issues reported by the day are in a past-day list, each
    presented as of the day, and the status filter judges that
    presentation, not today's status.
    """
    if status is not None:
        status = validation.require_choice(status, "status", ISSUE_STATUSES)
    if severity is not None:
        severity = validation.require_choice(severity, "severity", SEVERITIES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else None
    rows = store.conn.execute(
        "SELECT id, premises_id, schedule_id, reported_by_staff_id,"
        " reported_on, category, severity, status, resolved_on"
        " FROM cleaning_issues ORDER BY reported_on, id"
    ).fetchall()
    issues = []
    for row in rows:
        issue = dict(row)
        if severity is not None and issue["severity"] != severity:
            continue
        if day is not None:
            if str(issue["reported_on"]) > day.isoformat():
                continue
            issue = _present_issue_as_of(issue, day)
        if status is not None and issue["status"] != status:
            continue
        issues.append(issue)
    return issues


def _cleaning_report_body(store: Store, day: date) -> entries.Record:
    schedules = list_schedules(store, as_of=day)
    visits = list_visits(store, as_of=day)
    issues = list_issues(store, as_of=day)
    due = [v for v in visits if str(v["scheduled_on"]) <= day.isoformat()]
    decided = helpers.select(due, "status=completed|missed")
    completed = helpers.select(visits, "status=completed")
    checked = helpers.select(completed, "quality=pass|fail")
    overdue = [
        v for v in visits if v["status"] == "scheduled" and str(v["scheduled_on"]) < day.isoformat()
    ]
    minutes = [int(v["actual_minutes"]) for v in completed if v["actual_minutes"] is not None]
    open_issues = helpers.select(issues, "status=open")
    return {
        "as_of": day.isoformat(),
        "schedules": [
            helpers.project(
                s,
                "schedule_id=id code premises_id supplier_id frequency status visits "
                "completed_visits missed_visits",
            )
            for s in schedules
        ],
        "overdue_visits": overdue,
        "open_issues": open_issues,
        "totals": {
            "schedules": len(schedules),
            "active_schedules": helpers.status_count(schedules, "active"),
            "visits": len(visits),
            "completed": len(completed),
            **helpers.field_totals(visits, "status", "missed cancelled"),
            "overdue_scheduled": len(overdue),
            "completion_rate": (
                round(len(helpers.select(decided, "status=completed")) / len(decided), 3)
                if decided
                else None
            ),
            "quality_pass_rate": (
                round(helpers.count(checked, "quality=pass") / len(checked), 3) if checked else None
            ),
            "average_actual_minutes": round(sum(minutes) / len(minutes), 1) if minutes else None,
            "open_issues": len(open_issues),
            "open_high_issues": helpers.count(open_issues, "severity=high"),
        },
    }


cleaning_report = listing.report_maker(_cleaning_report_body)
