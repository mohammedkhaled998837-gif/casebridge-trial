"""Backups: jobs, runs, staleness, restore tests, coverage."""

import pytest

from casebridge import backups, it_access
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _job(clinic, code="NIGHTLY", **kwargs):
    store = clinic["store"]
    system = it_access.add_system(
        store,
        ACTOR,
        name=f"Case system {code}",
        category="case_management",
        owner_staff_id=clinic["supervisor"]["id"],
    )
    job = backups.add_job(
        store,
        ACTOR,
        system_id=system["id"],
        code=code,
        name="Nightly backup",
        encrypted=True,
        owner_staff_id=clinic["supervisor"]["id"],
        **kwargs,
    )
    return system, job


def test_job_validation_and_duplicate(clinic):
    store = clinic["store"]
    system, job = _job(clinic)
    assert job["stale"] is None and job["never_succeeded"] is True
    assert job["restore_test_due"] is True  # never tested
    with pytest.raises(RuleError):
        backups.add_job(store, ACTOR, system_id=system["id"], code="nightly", name="dup")
    with pytest.raises(ValidationError):
        backups.add_job(
            store, ACTOR, system_id=system["id"], code="HOURLY", name="x", frequency="hourly"
        )


def test_runs_staleness_and_failure_streak(clinic):
    store = clinic["store"]
    _, job = _job(clinic)
    with pytest.raises(ValidationError):  # success needs size
        backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10")
    with pytest.raises(ValidationError):  # failure needs reason
        backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10", status="failed")
    run = backups.record_run(
        store,
        ACTOR,
        job_id=job["id"],
        started_on="2026-01-10",
        size_bytes=50_000_000,
        duration_minutes=12,
        checksum_ref="vault-ref-1",
    )
    assert run["status"] == "success"
    fresh = backups.list_jobs(store, as_of="2026-01-12", stale_after_days=2)[0]
    assert fresh["stale"] is False and fresh["last_success_on"] == "2026-01-10"
    stale = backups.list_jobs(store, as_of="2026-01-13", stale_after_days=2)[0]
    assert stale["stale"] is True  # clinic target 2 days, age 3
    for day in ("2026-01-13", "2026-01-14"):
        backups.record_run(
            store,
            ACTOR,
            job_id=job["id"],
            started_on=day,
            status="failed",
            failure_reason="disk full",
        )
    report = backups.backups_report(store, as_of="2026-01-14", stale_after_days=2)
    assert report["totals"]["failing"] == 1
    assert report["jobs"][0]["failure_streak"] == 2
    assert len(backups.list_runs(store, status="failed")) == 2


def test_restore_test_guards(clinic):
    store = clinic["store"]
    _, job = _job(clinic)
    run = backups.record_run(
        store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=1000
    )
    with pytest.raises(RuleError):  # owner cannot test own job
        backups.record_restore_test(
            store,
            ACTOR,
            job_id=job["id"],
            tested_on="2026-01-11",
            tester_staff_id=clinic["supervisor"]["id"],
            records_verified=10,
        )
    with pytest.raises(ValidationError):  # passed needs verified records
        backups.record_restore_test(
            store,
            ACTOR,
            job_id=job["id"],
            tested_on="2026-01-11",
            tester_staff_id=clinic["attorney"]["id"],
        )
    detail = backups.record_restore_test(
        store,
        ACTOR,
        job_id=job["id"],
        tested_on="2026-01-11",
        tester_staff_id=clinic["attorney"]["id"],
        run_id=run["id"],
        duration_minutes=20,
        records_verified=250,
    )
    assert detail["restore_test_due"] is False
    assert detail["last_restore_test_on"] == "2026-01-11"
    later = backups.list_jobs(store, as_of="2026-05-01")[0]
    assert later["restore_test_due"] is True  # 90-day interval passed
    with pytest.raises(ValidationError):  # failed test needs note
        backups.record_restore_test(
            store,
            ACTOR,
            job_id=job["id"],
            tested_on="2026-01-12",
            tester_staff_id=clinic["attorney"]["id"],
            status="failed",
        )


def test_retention_prune_eligibility_and_uncovered(clinic):
    store = clinic["store"]
    system, job = _job(clinic, retention_days=30)
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2025-11-01", size_bytes=1000)
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=1000)
    detail = backups.list_jobs(store, as_of="2026-01-15")[0]
    assert len(detail["prune_eligible_runs"]) == 1
    it_access.add_system(store, ACTOR, name="Email archive", category="email")
    report = backups.backups_report(store, as_of="2026-01-15", stale_after_days=None)
    assert report["totals"]["uncovered_systems"] == 1
    assert report["uncovered_systems"][0]["name"] == "Email archive"
    assert report["totals"]["unencrypted"] == 0


def test_job_transitions(clinic):
    store = clinic["store"]
    _, job = _job(clinic)
    paused = backups.transition_job(store, ACTOR, job["id"], to_status="paused")
    assert paused["stale"] is False  # paused jobs are not flagged stale
    with pytest.raises(ValidationError):  # retire needs note
        backups.transition_job(store, ACTOR, job["id"], to_status="retired")
    retired = backups.transition_job(
        store, ACTOR, job["id"], to_status="retired", note="replaced by cloud backup"
    )
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=1)


def test_stale_target_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    _, job = _job(clinic)
    # Never succeeded is a fact; stale needs the clinic's own target.
    never = backups.list_jobs(store, as_of="2026-01-20")[0]
    assert never["never_succeeded"] is True and never["stale"] is None
    judged = backups.list_jobs(store, as_of="2026-01-20", stale_after_days=5)[0]
    assert judged["stale"] is True
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=1000)
    # Age on 2026-01-20 is 10 days by hand.
    assert backups.list_jobs(store, as_of="2026-01-20")[0]["stale"] is None
    assert backups.list_jobs(store, as_of="2026-01-20", stale_after_days=5)[0]["stale"] is True
    assert backups.list_jobs(store, as_of="2026-01-20", stale_after_days=10)[0]["stale"] is False
    assert backups.list_jobs(store, as_of="2026-01-20", stale_after_days=20)[0]["stale"] is False
    with pytest.raises(ValidationError):
        backups.list_jobs(store, as_of="2026-01-20", stale_after_days=-1)
    report = backups.backups_report(store, as_of="2026-01-20", stale_after_days=5)
    assert report["stale_after_days"] == 5 and report["totals"]["stale"] == 1
    assert not hasattr(backups, "STALE_AFTER_DAYS")
