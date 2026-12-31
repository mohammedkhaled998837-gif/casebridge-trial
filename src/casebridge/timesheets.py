"""Staff timesheets and time entries for payroll preparation.

Operations only. A timesheet records the minutes a staff member
worked in a Monday-start week, split by category and optionally by
matter. Approval is by a supervisor or coordinator, never the staff
member themselves; locking freezes an approved week for payroll.
Casebridge never calculates pay, overtime rates or leave balances:
contracted minutes are the clinic's own figure and overtime here is
simply recorded minutes beyond it.
"""

from datetime import date, timedelta

from . import helpers, history, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

TIMESHEET_STATUSES = ("draft", "submitted", "approved", "rejected", "locked")
TIME_CATEGORIES = tuple(
    "casework intake supervision training outreach administration travel other".split()
)
APPROVER_ROLES = validation.LEAD_ROLES
EDITABLE_STATUSES = ("draft", "rejected")


def _week_start(value: object) -> date:
    day = validation.parse_date(value, "week_start_on")
    if day.weekday() != 0:
        raise ValidationError("week_start_on must be a Monday")
    return day


def timesheet_detail(
    conn: helpers.Conn, timesheet_id: int, *, as_of: date | None = None
) -> helpers.Record:
    sheet = helpers.row_dict(helpers.get_row(conn, "timesheets", timesheet_id))
    entries = helpers.select_rows(
        conn, "time_entries WHERE timesheet_id = ? ORDER BY work_date, id", (timesheet_id,)
    )
    if as_of is not None:
        history.restore(conn, "timesheets", sheet, as_of)
        entries = [e for e in entries if e["work_date"] <= as_of.isoformat()]
        for key, status in (
            ("locked_on", "approved"),
            ("decided_on", "submitted"),
            ("submitted_on", "draft"),
        ):
            if sheet[key] and sheet[key] > as_of.isoformat():
                sheet.update(status=status)
                sheet[key] = None
        if sheet["status"] in ("draft", "submitted"):
            sheet.update(decided_by_staff_id=None, decision_note="")
    sheet["entries"] = entries
    total = helpers.field_sum(entries, "minutes")
    sheet["total_minutes"] = total
    contracted = helpers.row_int(sheet, "contracted_minutes")
    sheet.update(
        overtime_minutes=max(0, total - contracted) if contracted else 0,
        under_contract_minutes=max(0, contracted - total) if contracted else 0,
    )
    by_category: helpers.Counts = {}
    by_day: helpers.Counts = {}
    for entry in entries:
        by_category[helpers.row_text(entry, "category")] = by_category.get(
            helpers.row_text(entry, "category"), 0
        ) + helpers.row_int(entry, "minutes")
        by_day[helpers.row_text(entry, "work_date")] = by_day.get(
            helpers.row_text(entry, "work_date"), 0
        ) + int(entry["minutes"])
    sheet.update(
        minutes_by_category=by_category,
        minutes_by_day=by_day,
        week_end_on=(helpers.row_date(sheet, "week_start_on") + timedelta(days=6)).isoformat(),
    )
    helpers.parent_fields(conn, sheet, "staff", "staff_id", "name>staff_name role>staff_role")
    return sheet


def create_timesheet(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    week_start_on: object,
    max_week_minutes: int,
    contracted_minutes: int = 0,
) -> helpers.Record:
    actor = helpers.require_actor(actor)
    max_week_minutes = validation.require_int(max_week_minutes, "max_week_minutes", 1, 10080)
    week = _week_start(week_start_on)
    contracted_minutes = validation.require_int(
        contracted_minutes, "contracted_minutes", 0, max_week_minutes
    )
    with store.write() as conn:
        helpers.active_staff(conn, staff_id)
        if conn.execute(
            "SELECT id FROM timesheets WHERE staff_id = ? AND week_start_on = ?",
            (staff_id, week.isoformat()),
        ).fetchone():
            raise RuleError(f"staff {staff_id} already has a timesheet for week {week}")
        timesheet_id = helpers.insert_fields(
            conn,
            "timesheets",
            "staff_id week_start_on contracted_minutes",
            (staff_id, week, contracted_minutes),
        )
        return audited(
            conn,
            actor,
            "timesheets.create",
            "timesheets",
            timesheet_id,
            timesheet_detail,
            week.isoformat(),
        )


def _editable_sheet(conn: helpers.Conn, timesheet_id: int) -> helpers.Row:
    sheet = helpers.get_row(conn, "timesheets", timesheet_id)
    if sheet["status"] not in EDITABLE_STATUSES:
        raise StateError(
            f"timesheet {timesheet_id} is {sheet['status']}; entries can no longer change"
        )
    return sheet


def add_entry(
    store: Store,
    actor: str,
    *,
    timesheet_id: int,
    work_date: object,
    minutes: int,
    max_day_minutes: int,
    max_week_minutes: int,
    category: str = "casework",
    matter_id: int | None = None,
    note: str = "",
) -> helpers.Record:
    actor, day = helpers.actor_date(actor, work_date, "work_date")
    validation.require_not_future(day, "work_date")
    max_day_minutes = validation.require_int(max_day_minutes, "max_day_minutes", 1, 1440)
    max_week_minutes = validation.require_int(max_week_minutes, "max_week_minutes", 1, 10080)
    minutes = validation.require_int(minutes, "minutes", minimum=1, maximum=1440)
    category = validation.require_choice(category, "category", TIME_CATEGORIES)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        sheet = _editable_sheet(conn, timesheet_id)
        week = helpers.row_date(sheet, "week_start_on")
        if not week <= day <= week + timedelta(days=6):
            raise ValidationError("work_date falls outside the timesheet week")
        helpers.check_ref(conn, "matters", matter_id)
        day_total = helpers.sum_rows(
            conn,
            "minutes",
            "time_entries WHERE timesheet_id = ? AND work_date = ?",
            (timesheet_id, day.isoformat()),
        )
        if day_total + minutes > max_day_minutes:
            raise RuleError(f"day exceeds the clinic limit max_day_minutes={max_day_minutes}")
        week_total = helpers.sum_rows(
            conn, "minutes", "time_entries WHERE timesheet_id = ?", (timesheet_id,)
        )
        if week_total + minutes > max_week_minutes:
            raise RuleError(f"week exceeds the clinic limit max_week_minutes={max_week_minutes}")
        entry_id = helpers.insert_fields(
            conn,
            "time_entries",
            "timesheet_id work_date category matter_id minutes note",
            (timesheet_id, day, category, matter_id, minutes, note),
        )
        helpers.audit(conn, actor, "timesheets.entry.add", "time_entries", entry_id, category)
        return timesheet_detail(conn, timesheet_id)


def remove_entry(store: Store, actor: str, entry_id: int) -> helpers.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        entry = helpers.get_row(conn, "time_entries", entry_id)
        timesheet_id = helpers.row_int(entry, "timesheet_id")
        _editable_sheet(conn, timesheet_id)
        conn.execute("DELETE FROM time_entries WHERE id = ?", (entry_id,))
        helpers.audit(conn, actor, "timesheets.entry.remove", "time_entries", entry_id, "")
        return timesheet_detail(conn, timesheet_id)


def submit_timesheet(
    store: Store, actor: str, timesheet_id: int, *, on: object = None
) -> helpers.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        sheet = _editable_sheet(conn, timesheet_id)
        detail = timesheet_detail(conn, timesheet_id)
        if detail["total_minutes"] == 0:
            raise RuleError("an empty timesheet cannot be submitted")
        if day < helpers.row_date(sheet, "week_start_on"):
            raise ValidationError("submission date cannot precede the week")
        history.remember(conn, "timesheets", sheet, day)
        helpers.update_fields(
            conn,
            "timesheets",
            timesheet_id,
            "status submitted_on decided_by_staff_id decided_on decision_note",
            ("submitted", day, None, None, ""),
        )
        return audited(
            conn, actor, "timesheets.submit", "timesheets", timesheet_id, timesheet_detail
        )


def decide_timesheet(
    store: Store,
    actor: str,
    timesheet_id: int,
    *,
    decision: str,
    decided_by_staff_id: int,
    on: object = None,
    note: str = "",
) -> helpers.Record:
    actor, decision = helpers.actor_choice(actor, decision, "decision", ("approved", "rejected"))
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    if decision == "rejected" and not note:
        raise ValidationError("rejecting a timesheet needs a note")
    with store.write() as conn:
        sheet = helpers.get_row(conn, "timesheets", timesheet_id)
        if sheet["status"] != "submitted":
            raise StateError(f"timesheet {timesheet_id} is {sheet['status']}; cannot decide it")
        decider = helpers.active_staff(conn, decided_by_staff_id)
        if decider["role"] not in APPROVER_ROLES:
            raise RuleError("only a supervisor or coordinator can decide a timesheet")
        if decided_by_staff_id == helpers.row_int(sheet, "staff_id"):
            raise RuleError("a timesheet cannot be decided by the staff member themselves")
        if sheet["submitted_on"] and day < helpers.row_date(sheet, "submitted_on"):
            raise ValidationError("decision date cannot precede the submission date")
        helpers.update_fields(
            conn,
            "timesheets",
            timesheet_id,
            "status decided_by_staff_id decided_on decision_note",
            (decision, decided_by_staff_id, day, note),
        )
        helpers.audit(conn, actor, f"timesheets.{decision}", "timesheets", timesheet_id, "")
        return timesheet_detail(conn, timesheet_id)


def lock_timesheet(
    store: Store, actor: str, timesheet_id: int, *, on: object = None
) -> helpers.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        sheet = helpers.get_row(conn, "timesheets", timesheet_id)
        if sheet["status"] != "approved":
            raise StateError(f"timesheet {timesheet_id} is {sheet['status']}; only approved locks")
        helpers.update_fields(conn, "timesheets", timesheet_id, "status locked_on", ("locked", day))
        return audited(conn, actor, "timesheets.lock", "timesheets", timesheet_id, timesheet_detail)


def copy_week(
    store: Store,
    actor: str,
    *,
    timesheet_id: int,
    source_timesheet_id: int,
    max_day_minutes: int,
    max_week_minutes: int,
) -> helpers.Record:
    """Copy another week's entries into an editable sheet, day-shifted.

    The usual case is last week into this week for staff with a stable
    pattern. Entries land on the same weekday; matter links carry
    over. The target must be empty so a copy never doubles a week.
    The clinic's current day/week limits apply exactly as in
    add_entry: a copy must not smuggle in a week the clinic's own
    limits now refuse.
    """
    actor = helpers.require_actor(actor)
    max_day_minutes = validation.require_int(max_day_minutes, "max_day_minutes", 1, 1440)
    max_week_minutes = validation.require_int(max_week_minutes, "max_week_minutes", 1, 10080)
    if timesheet_id == source_timesheet_id:
        raise ValidationError("a timesheet cannot be copied into itself")
    with store.write() as conn:
        target = _editable_sheet(conn, timesheet_id)
        source = helpers.get_row(conn, "timesheets", source_timesheet_id)
        if helpers.row_int(source, "staff_id") != helpers.row_int(target, "staff_id"):
            raise RuleError("entries can only be copied between the same staff member's sheets")
        existing = helpers.row_count(conn, "time_entries WHERE timesheet_id = ?", (timesheet_id,))
        if existing:
            raise RuleError("the target timesheet already has entries; copy needs an empty week")
        shift = helpers.row_date(target, "week_start_on") - date.fromisoformat(
            helpers.row_text(source, "week_start_on")
        )
        entries = conn.execute(
            "SELECT * FROM time_entries WHERE timesheet_id = ? ORDER BY work_date, id",
            (source_timesheet_id,),
        ).fetchall()
        if not entries:
            raise RuleError("the source timesheet has no entries to copy")
        per_day: dict[str, int] = {}
        for entry in entries:
            day_key = helpers.row_text(entry, "work_date")
            per_day[day_key] = per_day.get(day_key, 0) + helpers.row_int(entry, "minutes")
        if any(total > max_day_minutes for total in per_day.values()):
            raise RuleError(f"day exceeds the clinic limit max_day_minutes={max_day_minutes}")
        if sum(per_day.values()) > max_week_minutes:
            raise RuleError(f"week exceeds the clinic limit max_week_minutes={max_week_minutes}")
        latest = max(helpers.row_date(entry, "work_date") + shift for entry in entries)
        validation.require_not_future(latest, "work_date")
        for entry in entries:
            new_day = helpers.row_date(entry, "work_date") + shift
            helpers.insert_fields(
                conn,
                "time_entries",
                "timesheet_id work_date category matter_id minutes note",
                (
                    timesheet_id,
                    new_day,
                    entry["category"],
                    entry["matter_id"],
                    helpers.row_int(entry, "minutes"),
                    entry["note"],
                ),
            )
        helpers.audit(
            conn,
            actor,
            "timesheets.copy_week",
            "timesheets",
            timesheet_id,
            f"from={source_timesheet_id} entries={len(entries)}",
        )
        return timesheet_detail(conn, timesheet_id)


list_timesheets = listing.detail_lister(
    "timesheets|week_start_on, staff_id, id|staff_id:int? status:str? week_start_on:object",
    timesheet_detail,
    (
        ("eq", "staff_id", "staff_id"),
        ("choice", "status", "status", TIMESHEET_STATUSES),
        ("clause_monday", "week_start_on = ?", "week_start_on", "week_start_on"),
    ),
)


def timesheets_report(
    store: Store, *, week_start_on: object = None, as_of: object = None
) -> helpers.Record:
    day = validation.as_of_day(as_of)
    if week_start_on is not None:
        week = _week_start(week_start_on)
    else:
        week = day - timedelta(days=day.weekday())
    sheets = [
        timesheet_detail(store.conn, row["id"], as_of=day)
        for row in store.conn.execute(
            "SELECT id FROM timesheets WHERE week_start_on = ? ORDER BY staff_id,id",
            (week.isoformat(),),
        )
    ]
    active_staff_value = helpers.rows_dict(
        store.conn.execute(
            "SELECT id, name, role FROM staff WHERE active = 1 ORDER BY id"
        ).fetchall()
    )
    covered = {helpers.row_int(s, "staff_id") for s in sheets}
    missing = [s for s in active_staff_value if helpers.row_int(s, "id") not in covered]
    awaiting = helpers.matching(sheets, "status", "submitted")
    approved = [s for s in sheets if s["status"] in ("approved", "locked")]
    by_category: helpers.Counts = {}
    for sheet in approved:
        for category, minutes in sheet["minutes_by_category"].items():
            by_category[category] = by_category.get(category, 0) + int(minutes)
    totals: dict[int, int] = {}
    for sheet in approved:
        for entry in sheet["entries"]:
            matter = entry["matter_id"]
            if matter is not None:
                totals[matter] = totals.get(matter, 0) + entry["minutes"]
    matter_minutes = [
        {"matter_id": k, "minutes": v} for k, v in sorted(totals.items(), key=lambda pair: -pair[1])
    ]
    return {
        "week_start_on": week.isoformat(),
        "week_end_on": (week + timedelta(days=6)).isoformat(),
        "as_of": day.isoformat(),
        "totals": {
            "active_staff": len(active_staff_value),
            "timesheets": len(sheets),
            "missing_timesheets": len(missing),
            "awaiting_decision": len(awaiting),
            "approved_or_locked": len(approved),
            "locked": helpers.status_count(sheets, "locked"),
            "approved_minutes": helpers.field_sum(approved, "total_minutes"),
            "approved_overtime_minutes": helpers.field_sum(approved, "overtime_minutes"),
            "draft_minutes": sum(
                helpers.row_int(s, "total_minutes")
                for s in sheets
                if s["status"] in EDITABLE_STATUSES
            ),
        },
        "approved_minutes_by_category": by_category,
        "matter_minutes": matter_minutes,
        "missing_staff": missing,
        "awaiting_decision": awaiting,
        "timesheets": sheets,
    }
