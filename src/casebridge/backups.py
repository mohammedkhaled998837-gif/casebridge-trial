"""Backup jobs, runs and restore tests for IT systems.

Operations only. Each backup job belongs to a registered IT system
and records its schedule, retention window and whether backups are
encrypted. Runs record success/partial/failure with size and
duration; a failed run must say why. Restore tests prove a backup
can actually be read back — the tester is not the job owner, and a
job whose last successful restore test is older than its interval
(or that has never had one) is flagged. Staleness is judged only
against the clinic's own stale-after target, passed explicitly;
without one it is not assessed, and a job that never succeeded is
reported as that fact. Backup contents, credentials and secrets are never stored;
``checksum_ref`` is an opaque reference the clinic keeps elsewhere.
"""

from datetime import date, timedelta
from typing import cast

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

FREQUENCIES = ("daily", "weekly", "monthly")
JOB_STATUSES = ("active", "paused", "retired")
RUN_STATUSES = ("success", "partial", "failed")
TEST_STATUSES = ("passed", "partial", "failed")
TRANSITIONS = {"active": ("paused", "retired"), "paused": ("active", "retired"), "retired": ()}


def _stale_target(value: int | None) -> int | None:
    if value is None:
        return None
    return validation.require_int(value, "stale_after_days", minimum=0, maximum=3650)


def _job_flags(
    conn: entries.Conn,
    job: entries.Record,
    day: date,
    job_id: int,
    stale_after_days: int | None = None,
) -> None:
    system = helpers.get_row(conn, "it_systems", int(job["system_id"]))
    job["system_name"] = str(system["name"])
    job["system_status"] = str(system["status"])
    job["encrypted"] = bool(job["encrypted"])
    if job["owner_staff_id"] is not None:
        job["owner_name"] = helpers.row_name(conn, "staff", job["owner_staff_id"])
    else:
        job["owner_name"] = None
    runs = helpers.select_rows(
        conn, "backup_runs WHERE job_id = ? ORDER BY started_on DESC, id DESC", (job_id,)
    )
    job["runs"] = runs
    job["run_count"] = len(runs)
    successes = [r for r in runs if r["status"] == "success"]
    job["last_success_on"] = successes[0]["started_on"] if successes else None
    job["last_run_status"] = runs[0]["status"] if runs else None
    streak = 0
    for run in runs:
        if run["status"] == "failed":
            streak += 1
        else:
            break
    job["failure_streak"] = streak
    job["never_succeeded"] = job["last_success_on"] is None
    if job["status"] != "active":
        job["stale"] = False
    elif stale_after_days is None:
        job["stale"] = None
    else:
        job["stale"] = bool(
            job["never_succeeded"]
            or entries.days_since(job, "last_success_on", day) > stale_after_days
        )
    tests = helpers.select_rows(
        conn, "restore_tests WHERE job_id = ? ORDER BY tested_on DESC, id DESC", (job_id,)
    )
    job["restore_tests"] = tests
    passed = [t for t in tests if t["status"] == "passed"]
    job["last_passed_restore_on"] = passed[0]["tested_on"] if passed else None
    interval = int(job["restore_test_interval_days"])
    job["restore_test_due"] = bool(
        job["status"] == "active"
        and (
            job["last_passed_restore_on"] is None
            or entries.days_since(job, "last_passed_restore_on", day) > interval
        )
    )
    retention_cutoff = day - timedelta(days=int(job["retention_days"]))
    job["prune_eligible_runs"] = [
        r for r in runs if str(r["started_on"]) < retention_cutoff.isoformat()
    ]
    job["total_size_bytes"] = sum(int(r["size_bytes"]) for r in runs)


def job_detail(
    conn: entries.Conn,
    job_id: int,
    *,
    as_of: date | None = None,
    stale_after_days: int | None = None,
) -> entries.Record:
    job, day = helpers.detail_row(conn, "backup_jobs", job_id, as_of)
    _job_flags(conn, job, day, job_id, _stale_target(stale_after_days))
    return job


def add_job(
    store: Store,
    actor: str,
    *,
    system_id: int,
    code: str,
    name: str,
    frequency: str = "daily",
    retention_days: int = 30,
    encrypted: bool = False,
    owner_staff_id: int | None = None,
    restore_test_interval_days: int = 90,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code, 40)
    name = validation.require_text(name, "name")
    frequency, retention_days = helpers.choice_int(
        frequency, "frequency", FREQUENCIES, retention_days, "retention_days", 1, 3650
    )
    restore_test_interval_days = validation.require_int(
        restore_test_interval_days, "restore_test_interval_days", 7, 730
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        system = helpers.get_row(conn, "it_systems", system_id)
        if system["status"] == "retired":
            raise RuleError(f"IT system {system_id} is retired; no new backup jobs")
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        if conn.execute(
            "SELECT id FROM backup_jobs WHERE system_id = ? AND code = ?", (system_id, code)
        ).fetchone():
            raise RuleError(f"system {system_id} already has backup job {code}")
        job_id = helpers.insert_audited(
            conn,
            actor,
            "backup_jobs",
            "backups.job_add",
            system_id=system_id,
            code=code,
            name=name,
            frequency=frequency,
            retention_days=retention_days,
            encrypted=1 if encrypted else 0,
            owner_staff_id=owner_staff_id,
            restore_test_interval_days=restore_test_interval_days,
            note=note,
            audit_detail=code,
        )
        return job_detail(conn, job_id)


def transition_job(
    store: Store, actor: str, job_id: int, *, to_status: str, note: str = ""
) -> entries.Record:
    actor, to_status, note = helpers.actor_choice_note(
        actor, to_status, "status", JOB_STATUSES, note
    )
    with store.write() as conn:
        job = helpers.get_row(conn, "backup_jobs", job_id)
        current = str(job["status"])
        if to_status not in TRANSITIONS[current]:
            raise StateError(f"backup job {job_id} is {current}; cannot become {to_status}")
        if to_status == "retired" and not note:
            raise ValidationError("retiring a backup job requires a note")
        helpers.update_audited(
            conn,
            actor,
            "backup_jobs",
            job_id,
            "backups.job_transition",
            status=to_status,
            note=note or str(job["note"]),
            audit_detail=to_status,
        )
        return job_detail(conn, job_id)


def record_run(
    store: Store,
    actor: str,
    *,
    job_id: int,
    started_on: object,
    status: str = "success",
    size_bytes: int = 0,
    duration_minutes: int = 0,
    checksum_ref: str = "",
    failure_reason: str = "",
    note: str = "",
) -> entries.Record:
    actor, started = helpers.actor_date(actor, started_on, "started_on")
    if started > date.today():
        raise ValidationError("started_on must not be in the future")
    status, size_bytes = helpers.choice_int(
        status, "status", RUN_STATUSES, size_bytes, "size_bytes", 0, 10**15
    )
    duration_minutes = validation.require_int(
        duration_minutes, "duration_minutes", minimum=0, maximum=1440
    )
    checksum_ref = validation.optional_text(checksum_ref, "checksum_ref", max_len=200)
    failure_reason = validation.optional_text(failure_reason, "failure_reason")
    note = validation.optional_text(note, "note")
    if status == "failed" and not failure_reason:
        raise ValidationError("a failed backup run requires a failure reason")
    if status == "success" and size_bytes == 0:
        raise ValidationError("a successful backup run must record a non-zero size")
    with store.write() as conn:
        job = helpers.get_row(conn, "backup_jobs", job_id)
        if job["status"] == "retired":
            raise StateError(f"backup job {job_id} is retired")
        run_id = helpers.insert_audited(
            conn,
            actor,
            "backup_runs",
            "backups.run_record",
            job_id=job_id,
            started_on=started,
            status=status,
            size_bytes=size_bytes,
            duration_minutes=duration_minutes,
            checksum_ref=checksum_ref,
            failure_reason=failure_reason,
            note=note,
            audit_detail=status,
        )
        detail = job_detail(conn, job_id, as_of=started)
        run = cast(entries.Record, next(r for r in detail["runs"] if int(r["id"]) == run_id))
        run["job"] = {k: v for k, v in detail.items() if k not in ("runs", "restore_tests")}
        return run


def record_restore_test(
    store: Store,
    actor: str,
    *,
    job_id: int,
    tested_on: object,
    tester_staff_id: int,
    status: str = "passed",
    run_id: int | None = None,
    duration_minutes: int = 0,
    records_verified: int = 0,
    note: str = "",
) -> entries.Record:
    actor, tested = helpers.actor_date(actor, tested_on, "tested_on")
    if tested > date.today():
        raise ValidationError("tested_on must not be in the future")
    status, duration_minutes = helpers.choice_int(
        status, "status", TEST_STATUSES, duration_minutes, "duration_minutes", 0, 1440
    )
    records_verified = validation.require_int(
        records_verified, "records_verified", minimum=0, maximum=10**9
    )
    note = validation.optional_text(note, "note")
    if status == "passed" and records_verified == 0:
        raise ValidationError("a passed restore test must verify at least one record")
    if status == "failed" and not note:
        raise ValidationError("a failed restore test requires a note")
    with store.write() as conn:
        job = helpers.get_row(conn, "backup_jobs", job_id)
        if job["status"] == "retired":
            raise StateError(f"backup job {job_id} is retired")
        helpers.active_staff(conn, tester_staff_id)
        if job["owner_staff_id"] is not None and tester_staff_id == int(job["owner_staff_id"]):
            raise RuleError("the backup job owner cannot be its restore tester")
        if run_id is not None:
            run = helpers.get_row(conn, "backup_runs", run_id)
            if int(run["job_id"]) != job_id:
                raise RuleError(f"backup run {run_id} belongs to a different job")
            if run["status"] == "failed":
                raise RuleError("a failed backup run cannot be restore-tested")
            if tested < date.fromisoformat(str(run["started_on"])):
                raise ValidationError("tested_on must not precede the backup run")
        test_id = helpers.insert_fields(
            conn,
            "restore_tests",
            job_id=job_id,
            run_id=run_id,
            tested_on=tested,
            tester_staff_id=tester_staff_id,
            status=status,
            duration_minutes=duration_minutes,
            records_verified=records_verified,
            note=note,
        )
        if status == "passed":
            helpers.update_fields(conn, "backup_jobs", job_id, last_restore_test_on=tested)
        return audited(
            conn,
            actor,
            "backups.restore_test",
            "restore_tests",
            test_id,
            job_detail,
            status,
            as_of=tested,
            detail_id=job_id,
        )


def list_jobs(
    store: Store,
    *,
    status: str | None = None,
    system_id: int | None = None,
    as_of: object = None,
    stale_after_days: int | None = None,
) -> list[entries.Record]:
    """Backup jobs; stale judged only by the clinic's target.

    ``stale_after_days`` is the clinic's own choice; omitted, stale
    is not assessed (``None``) instead of judged against an invented
    schedule table.
    """
    return listing.detail_list(
        store,
        "backup_jobs|system_id, code",
        job_detail,
        (
            ("choice", "status", status, JOB_STATUSES),
            ("day", as_of),
            ("parent", "system_id", system_id, "it_systems"),
        ),
        detail_kwargs={"stale_after_days": _stale_target(stale_after_days)},
    )


def list_runs(
    store: Store, *, job_id: int | None = None, status: entries.OptText = None
) -> list[entries.Record]:
    runs = listing.row_list(
        store,
        "backup_runs|started_on DESC, id DESC",
        "*",
        (("choice", "status", status, RUN_STATUSES), ("parent", "job_id", job_id, "backup_jobs")),
    )
    for run in runs:
        job = helpers.get_row(store.conn, "backup_jobs", int(run["job_id"]))
        run["job_code"] = str(job["code"])
    return runs


def backups_report(
    store: Store, *, as_of: object = None, stale_after_days: int | None
) -> entries.Record:
    """Backup report; stale judged only by the clinic's target.

    ``stale_after_days`` must be passed explicitly: a number is the
    clinic's own choice, and None means stale is not assessed. The
    program invents no target of its own.
    """
    stale_after_days = _stale_target(stale_after_days)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    jobs = list_jobs(store, as_of=day, stale_after_days=stale_after_days)
    active = [j for j in jobs if j["status"] == "active"]
    # Active IT systems with no active backup job at all.
    covered = {int(j["system_id"]) for j in active}
    uncovered = helpers.rows_dict(
        store.conn.execute(
            "SELECT id, name, criticality FROM it_systems WHERE status = 'active' ORDER BY id"
        ).fetchall()
    )
    uncovered = [s for s in uncovered if int(s["id"]) not in covered]
    return {
        "as_of": day.isoformat(),
        "stale_after_days": stale_after_days,
        "jobs": jobs,
        "stale_jobs": [j for j in active if j["stale"]],
        "restore_test_due": [j for j in active if j["restore_test_due"]],
        "failing_jobs": [j for j in active if int(j["failure_streak"]) >= 2],
        "unencrypted_jobs": [j for j in active if not j["encrypted"]],
        "uncovered_systems": uncovered,
        "totals": {
            "jobs": len(jobs),
            "active": len(active),
            "stale": sum(1 for j in active if j["stale"]),
            "never_succeeded": sum(1 for j in active if j["never_succeeded"]),
            **helpers.flag_totals(active, "restore_test_due"),
            "failing": sum(1 for j in active if int(j["failure_streak"]) >= 2),
            "unencrypted": sum(1 for j in active if not j["encrypted"]),
            "uncovered_systems": len(uncovered),
            "prune_eligible_runs": sum(len(j["prune_eligible_runs"]) for j in jobs),
        },
    }


def prune_report(store: Store, *, as_of: object = None) -> entries.Record:
    """Runs past their job's retention window, with reclaimable bytes.

    Reporting only: Casebridge never deletes backups. The clinic
    prunes in its own backup tooling and can then retire or keep the
    run records as its audit trail.
    """
    day = validation.as_of_day(as_of)
    jobs = list_jobs(store, as_of=day)
    rows = []
    for job in jobs:
        eligible = job["prune_eligible_runs"]
        if eligible:
            rows.append(
                {
                    "job_id": job["id"],
                    "job_code": job["code"],
                    "system_name": job["system_name"],
                    "retention_days": job["retention_days"],
                    "eligible_runs": len(eligible),
                    "reclaimable_bytes": sum(int(r["size_bytes"]) for r in eligible),
                    "oldest_started_on": min(str(r["started_on"]) for r in eligible),
                }
            )
    return {
        "as_of": day.isoformat(),
        "jobs": rows,
        "totals": {
            "jobs": len(rows),
            "eligible_runs": sum(int(e["eligible_runs"]) for e in rows),
            "reclaimable_bytes": sum(int(e["reclaimable_bytes"]) for e in rows),
        },
    }
