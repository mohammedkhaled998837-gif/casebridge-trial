"""Premises and facilities: tenure, statutory checks, maintenance.

Checks (fire, electrical, gas, water, accessibility, security) carry
due dates; completing one can schedule the next. Maintenance jobs run
reported -> scheduled -> done with estimate/actual costs, and urgent
overdue work surfaces in the facilities report.
"""

from datetime import date

from . import entries, helpers, history, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError
from .store import Store

TENURES = ("lease", "owned", "licence", "shared")
CHECK_KINDS = ("fire", "electrical", "gas", "water", "accessibility", "security", "asbestos")
CHECK_RESULTS = ("pass", "fail", "advisory")
JOB_PRIORITIES = ("urgent", "routine", "planned")
JOB_STATUSES = ("reported", "scheduled", "done", "cancelled")


def add_premises(
    store: Store,
    actor: str,
    *,
    name: str,
    address: str = "",
    tenure: str = "lease",
    lease_start: object = None,
    lease_end: object = None,
    monthly_cost_cents: int = 0,
    rooms: int = 0,
    step_free: bool = False,
    landlord_contact: str = "",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    name, tenure = helpers.text_choice(name, "name", tenure, "tenure", TENURES, max_len=200)
    start = validation.parse_date(lease_start, "lease_start") if lease_start is not None else None
    end = validation.parse_date(lease_end, "lease_end") if lease_end is not None else None
    if start and end and end <= start:
        raise RuleError("lease_end must be after lease_start")
    cost = validation.require_int(
        monthly_cost_cents, "monthly_cost_cents", minimum=0, maximum=10**9
    )
    rooms = validation.require_int(rooms, "rooms", minimum=0, maximum=1000)
    with store.write() as conn:
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM premises WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        )
        if duplicate:
            raise RuleError(f"premises '{name}' already exists (id {duplicate['id']})")
        premises_id = helpers.insert_fields(
            conn,
            "premises",
            name=name,
            normalized_name=validation.normalize_name(name),
            address=validation.optional_text(address, "address"),
            tenure=tenure,
            lease_start=entries.iso_or_none(start),
            lease_end=entries.iso_or_none(end),
            monthly_cost_cents=cost,
            rooms=rooms,
            step_free=int(bool(step_free)),
            landlord_contact=validation.optional_text(
                landlord_contact, "landlord_contact", max_len=200
            ),
            note=validation.optional_text(note, "note"),
        )
        return audit_row(conn, actor, "premises.add", "premises", premises_id, name)


list_premises = listing.row_lister(
    "premises|name|include_inactive:bool=False", "*", "unless:include_inactive:active = 1"
)


def deactivate_premises(store: Store, actor: str, premises_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        premises = helpers.get_row(conn, "premises", premises_id)
        if not premises["active"]:
            raise StateError(f"premises {premises_id} is already inactive")
        open_jobs = helpers.row_count(
            conn,
            "maintenance_jobs WHERE premises_id = ? AND status IN ('reported', 'scheduled')",
            (premises_id,),
        )
        if open_jobs:
            raise StateError(f"premises {premises_id} has {open_jobs} open maintenance job(s)")
        history.remember(conn, "premises", premises)
        helpers.update_fields(conn, "premises", premises_id, active=0)
        return audit_row(conn, actor, "premises.deactivate", "premises", premises_id)


def schedule_check(
    store: Store,
    actor: str,
    *,
    premises_id: int,
    kind: str,
    due_on: object,
    contractor: str = "",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    kind, due = helpers.choice_date(kind, "kind", CHECK_KINDS, due_on, "due_on")
    with store.write() as conn:
        premises = helpers.get_row(conn, "premises", premises_id)
        if not premises["active"]:
            raise StateError(f"premises {premises_id} is inactive")
        pending = helpers.first_row(
            conn,
            "SELECT id FROM premises_checks WHERE premises_id = ? AND kind = ? AND done_on IS NULL",
            (premises_id, kind),
        )
        if pending:
            raise RuleError(
                f"a {kind} check is already pending (id {pending['id']}) for premises {premises_id}"
            )
        check_id = helpers.insert_fields(
            conn,
            "premises_checks",
            premises_id=premises_id,
            kind=kind,
            due_on=due.isoformat(),
            contractor=validation.optional_text(contractor, "contractor", max_len=200),
            note=validation.optional_text(note, "note"),
        )
        return audit_row(conn, actor, "premises.check_schedule", "premises_checks", check_id, kind)


def complete_check(
    store: Store,
    actor: str,
    check_id: int,
    *,
    result: str,
    done_on: object = None,
    next_due_on: object = None,
    cost_cents: int = 0,
    note: entries.OptText = None,
) -> entries.Record:
    actor, result = helpers.actor_choice(actor, result, "result", CHECK_RESULTS)
    done = validation.parse_date(done_on, "done_on") if done_on is not None else date.today()
    next_due = (
        validation.parse_date(next_due_on, "next_due_on") if next_due_on is not None else None
    )
    if done > validation.today():
        raise RuleError("done_on is in the future; record completion when it happens")
    if next_due is not None and next_due <= done:
        raise RuleError("next_due_on must be after done_on")
    cost = validation.require_int(cost_cents, "cost_cents", minimum=0, maximum=10**9)
    with store.write() as conn:
        check = helpers.get_row(conn, "premises_checks", check_id)
        if check["done_on"] is not None:
            raise StateError(f"check {check_id} is already completed")
        history.remember(conn, "premises_checks", check, done)
        conn.execute(
            "UPDATE premises_checks SET done_on = ?, result = ?, next_due_on = ?,"
            " cost_cents = ?, note = COALESCE(?, note), updated_at = ? WHERE id = ?",
            (
                done.isoformat(),
                result,
                entries.iso_or_none(next_due),
                cost,
                validation.optional_text(note, "note") if note is not None else None,
                helpers.now_iso(),
                check_id,
            ),
        )
        follow_up_id = None
        if next_due is not None:
            follow_up_id = helpers.insert_fields(
                conn,
                "premises_checks",
                premises_id=check["premises_id"],
                kind=check["kind"],
                due_on=next_due.isoformat(),
                contractor=check["contractor"],
            )
        helpers.audit(conn, actor, "premises.check_complete", "premises_checks", check_id, result)
        view = helpers.row_dict(helpers.get_row(conn, "premises_checks", check_id))
        view["follow_up_check_id"] = follow_up_id
        return view


def report_job(
    store: Store,
    actor: str,
    *,
    premises_id: int,
    title: str,
    priority: str = "routine",
    reported_on: object = None,
    due_on: object = None,
    contractor: str = "",
    estimated_cents: int = 0,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    title, priority = helpers.text_choice(title, "title", priority, "priority", JOB_PRIORITIES)
    reported = (
        validation.parse_date(reported_on, "reported_on")
        if reported_on is not None
        else date.today()
    )
    validation.require_not_future(reported, "reported_on")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else None
    if due is not None and due < reported:
        raise RuleError("due_on must not be before reported_on")
    estimate = validation.require_int(estimated_cents, "estimated_cents", minimum=0, maximum=10**9)
    with store.write() as conn:
        premises = helpers.get_row(conn, "premises", premises_id)
        if not premises["active"]:
            raise StateError(f"premises {premises_id} is inactive")
        job_id = helpers.insert_fields(
            conn,
            "maintenance_jobs",
            premises_id=premises_id,
            title=title,
            priority=priority,
            reported_on=reported.isoformat(),
            due_on=entries.iso_or_none(due),
            contractor=validation.optional_text(contractor, "contractor", max_len=200),
            estimated_cents=estimate,
            note=validation.optional_text(note, "note"),
        )
        return audit_row(conn, actor, "premises.job_report", "maintenance_jobs", job_id, priority)


def transition_job(
    store: Store,
    actor: str,
    job_id: int,
    status: str,
    *,
    on: object = None,
    actual_cents: int | None = None,
    contractor: entries.OptText = None,
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, status, "status", JOB_STATUSES)
    when = validation.parse_date(on, "on") if on is not None else date.today()
    if when > validation.today():
        raise RuleError("job transition date is in the future")
    allowed = {
        "reported": ("scheduled", "done", "cancelled"),
        "scheduled": ("done", "cancelled"),
        "done": (),
        "cancelled": (),
    }
    with store.write() as conn:
        job = helpers.get_row(conn, "maintenance_jobs", job_id)
        if status not in allowed[str(job["status"])]:
            raise StateError(f"job {job_id} cannot move {job['status']} -> {status}")
        actual = (
            validation.require_int(actual_cents, "actual_cents", minimum=0, maximum=10**9)
            if actual_cents is not None
            else job["actual_cents"]
        )
        history.remember(conn, "maintenance_jobs", job, when)
        helpers.update_fields(
            conn,
            "maintenance_jobs",
            job_id,
            status=status,
            completed_on=helpers.keep_unless(when.isoformat(), status, "done"),
            actual_cents=actual,
            contractor=helpers.keep_none(
                validation.optional_text(contractor, "contractor", max_len=200)
                if contractor is not None
                else None
            ),
        )
        return audit_row(conn, actor, "premises.job_transition", "maintenance_jobs", job_id, status)


def _facilities_report_body(
    store: Store, when: date, checks_within_days: int = 30, leases_within_days: int = 180
) -> entries.Record:
    premises = list_premises(store, include_inactive=True)
    for site in premises:
        history.restore(store.conn, "premises", site, when)
    premises = [site for site in premises if site["active"]]
    active = {site["id"] for site in premises}
    end = when.isoformat()
    checks = helpers.query_dicts(
        store.conn,
        "SELECT c.*, p.name AS premises_name FROM premises_checks c"
        " JOIN premises p ON p.id = c.premises_id"
        " WHERE (c.done_on IS NULL OR c.done_on > ?) AND c.due_on <= date(?, ?)"
        " AND NOT EXISTS (SELECT 1 FROM premises_checks earlier "
        " WHERE earlier.premises_id=c.premises_id AND earlier.kind=c.kind "
        " AND earlier.next_due_on=c.due_on AND earlier.done_on > ?)"
        " ORDER BY c.due_on",
        (end, end, f"+{int(checks_within_days)} days", end),
    )
    overdue_checks: list[entries.Record] = []
    due_soon_checks: list[entries.Record] = []
    for check in checks:
        if check["premises_id"] not in active:
            continue
        history.restore(store.conn, "premises_checks", check, when)
        if check["done_on"]:
            check.update(done_on=None, result=None, cost_cents=0, next_due_on=None)
        (overdue_checks if check["due_on"] < end else due_soon_checks).append(check)
    jobs = helpers.query_dicts(
        store.conn,
        "SELECT j.*, p.name AS premises_name FROM maintenance_jobs j"
        " JOIN premises p ON p.id = j.premises_id WHERE j.reported_on <= ?"
        " ORDER BY CASE j.priority WHEN 'urgent' THEN 0 WHEN 'routine' THEN 1 ELSE 2 END,"
        " j.due_on",
        (end,),
    )
    open_jobs = []
    for job in jobs:
        history.restore(store.conn, "maintenance_jobs", job, when)
        if job["completed_on"] and job["completed_on"] > end:
            job.update(status="reported", completed_on=None, actual_cents=None)
        if job["premises_id"] in active and job["status"] in ("reported", "scheduled"):
            open_jobs.append(job)
    leases_ending = [
        p
        for p in premises
        if p["lease_end"]
        and str(p["lease_end"])
        <= date.fromordinal(when.toordinal() + int(leases_within_days)).isoformat()
    ]
    return {
        "as_of": when.isoformat(),
        "premises": premises,
        "monthly_cost_cents": entries.total(premises, "monthly_cost_cents"),
        "overdue_checks": overdue_checks,
        "checks_due_30d": due_soon_checks,
        "checks_within_days": checks_within_days,
        "leases_within_days": leases_within_days,
        "open_jobs": open_jobs,
        "overdue_jobs": [
            j for j in open_jobs if j["due_on"] and str(j["due_on"]) < when.isoformat()
        ],
        "leases_ending_180d": leases_ending,
    }


facilities_report = listing.report_maker(_facilities_report_body)
