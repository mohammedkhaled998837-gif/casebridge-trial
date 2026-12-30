"""Backup as-of reports keep each day's own runs and restore tests.

Hand calculation: successful runs on 2025-12-01 (500 bytes) and
2026-01-10 (1,000 bytes), a passed restore test on 2026-01-11,
failed runs on 2026-01-13 and 2026-01-14, then a successful run on
2026-01-20 (2,000 bytes) and another passed restore test on
2026-01-21. With a two-day stale target, 2026-01-12 is two days
after the last success and is not stale; 2026-01-14 is four days
after it, is stale, and has a two-run failure streak. The later
success and restore test belong to 2026-01-21, not to either
earlier day. Retention is 30 days, so only the December run is
prune-eligible on 2026-01-12.
"""

from casebridge import backups, it_access
from tests.conftest import ACTOR


def test_backup_asof_ignores_later_runs_and_restore_tests(clinic):
    store = clinic["store"]
    system = it_access.add_system(
        store,
        ACTOR,
        name="Case system",
        category="case_management",
        owner_staff_id=clinic["supervisor"]["id"],
    )
    job = backups.add_job(
        store,
        ACTOR,
        system_id=system["id"],
        code="NIGHTLY",
        name="Nightly backup",
        encrypted=True,
        owner_staff_id=clinic["supervisor"]["id"],
        retention_days=30,
        restore_test_interval_days=90,
    )
    for started_on, size_bytes in (("2025-12-01", 500), ("2026-01-10", 1_000)):
        backups.record_run(
            store, ACTOR, job_id=job["id"], started_on=started_on, size_bytes=size_bytes
        )
    backups.record_restore_test(
        store,
        ACTOR,
        job_id=job["id"],
        tested_on="2026-01-11",
        tester_staff_id=clinic["attorney"]["id"],
        records_verified=10,
    )
    for started_on in ("2026-01-13", "2026-01-14"):
        backups.record_run(
            store,
            ACTOR,
            job_id=job["id"],
            started_on=started_on,
            status="failed",
            failure_reason="disk full",
        )
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-20", size_bytes=2_000)
    backups.record_restore_test(
        store,
        ACTOR,
        job_id=job["id"],
        tested_on="2026-01-21",
        tester_staff_id=clinic["attorney"]["id"],
        records_verified=20,
    )

    january_12 = backups.list_jobs(store, as_of="2026-01-12", stale_after_days=2)[0]
    assert [run["started_on"] for run in january_12["runs"]] == ["2026-01-10", "2025-12-01"]
    assert [test["tested_on"] for test in january_12["restore_tests"]] == ["2026-01-11"]
    assert january_12["run_count"] == 2
    assert january_12["last_success_on"] == "2026-01-10"
    assert january_12["last_run_status"] == "success"
    assert january_12["failure_streak"] == 0
    assert january_12["stale"] is False
    assert january_12["last_passed_restore_on"] == "2026-01-11"
    assert january_12["last_restore_test_on"] == "2026-01-11"
    assert january_12["restore_test_due"] is False
    assert january_12["total_size_bytes"] == 1_500
    assert [run["started_on"] for run in january_12["prune_eligible_runs"]] == ["2025-12-01"]

    january_14 = backups.list_jobs(store, as_of="2026-01-14", stale_after_days=2)[0]
    assert january_14["run_count"] == 4
    assert january_14["last_success_on"] == "2026-01-10"
    assert january_14["last_run_status"] == "failed"
    assert january_14["failure_streak"] == 2
    assert january_14["stale"] is True
    assert january_14["last_passed_restore_on"] == "2026-01-11"
    assert january_14["total_size_bytes"] == 1_500
    report = backups.backups_report(store, as_of="2026-01-14", stale_after_days=2)
    assert report["totals"]["stale"] == 1
    assert report["totals"]["failing"] == 1
    assert report["totals"]["prune_eligible_runs"] == 1

    january_21 = backups.list_jobs(store, as_of="2026-01-21", stale_after_days=2)[0]
    assert january_21["run_count"] == 5
    assert january_21["last_success_on"] == "2026-01-20"
    assert january_21["failure_streak"] == 0
    assert january_21["stale"] is False
    assert january_21["last_passed_restore_on"] == "2026-01-21"
    assert january_21["last_restore_test_on"] == "2026-01-21"
    assert january_21["total_size_bytes"] == 3_500
