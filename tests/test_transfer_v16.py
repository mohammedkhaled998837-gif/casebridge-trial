"""Schema v16 export/import round trip and pre-v16 bundle import."""

from casebridge import backups, intakes, it_access, onboarding, rota, safety, transfer
from casebridge.store import Store
from tests.conftest import ACTOR

ROUND15_TABLES = (
    "rota_periods",
    "rota_shifts",
    "rota_swaps",
    "onboarding_cases",
    "onboarding_tasks",
    "probation_reviews",
    "safety_incidents",
    "safety_actions",
    "backup_jobs",
    "backup_runs",
    "restore_tests",
)


def _seed(clinic, desk_on=None):
    store = clinic["store"]
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    period = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="JAN26",
        title="January duty",
        starts_on="2026-01-05",
        ends_on="2026-01-06",
    )
    shift = rota.add_shift(
        store,
        ACTOR,
        max_shift_minutes=960,
        period_id=period["id"],
        staff_id=clinic["attorney"]["id"],
        shift_date="2026-01-05",
        start_minute=540,
        end_minute=1020,
    )
    rota.add_shift(
        store,
        ACTOR,
        max_shift_minutes=960,
        period_id=period["id"],
        staff_id=clinic["attorney"]["id"],
        shift_date="2026-01-06",
        start_minute=540,
        end_minute=1020,
    )
    rota.transition_period(store, ACTOR, period["id"], to_status="published", on="2026-01-02")
    if desk_on:
        desk_on("2026-01-05")
    rota.request_swap(store, ACTOR, shift_id=shift["id"], to_staff_id=starter["id"], reason="court")
    if desk_on:
        desk_on("2026-02-03")
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-02-02",
        probation_ends_on="2026-05-02",
        buddy_staff_id=clinic["attorney"]["id"],
        manager_staff_id=clinic["supervisor"]["id"],
    )
    onboarding.schedule_review(
        store,
        ACTOR,
        case_id=case["id"],
        kind="day_30",
        due_on="2026-03-04",
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    incident = safety.report_incident(
        store,
        ACTOR,
        reference="HS-001",
        description="Wet floor, no sign",
        occurred_on="2026-01-10",
        reported_on="2026-01-10",
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="medium",
    )
    safety.add_action(
        store,
        ACTOR,
        incident_id=incident["id"],
        title="Buy signs",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-01-17",
    )
    system = it_access.add_system(
        store,
        ACTOR,
        name="Case Manager Pro",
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
    )
    run = backups.record_run(
        store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=50_000_000
    )
    backups.record_restore_test(
        store,
        ACTOR,
        job_id=job["id"],
        tested_on="2026-01-11",
        tester_staff_id=clinic["attorney"]["id"],
        run_id=run["id"],
        records_verified=250,
    )


def test_v16_round_trip(clinic, tmp_path, desk_on):
    _seed(clinic, desk_on)
    bundle = transfer.export_bundle(clinic["store"])
    assert bundle["schema_version"] == 51
    for table in ROUND15_TABLES:
        assert bundle["tables"][table], table
    target = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        assert result["total_rows"] > 0
        for table in ROUND15_TABLES:
            assert result["counts"][table] == len(bundle["tables"][table])
        assert rota.rota_report(target, as_of="2026-01-05")["totals"]["pending_swaps"] == 1
        assert onboarding.onboarding_report(target, as_of="2026-02-03")["totals"]["open"] == 1
        assert (
            safety.safety_report(
                target,
                as_of="2026-01-12",
                critical_triage_days=None,
                high_triage_days=None,
                medium_triage_days=None,
                low_triage_days=None,
            )["totals"]["open"]
            == 1
        )
        assert (
            backups.backups_report(target, as_of="2026-01-12", stale_after_days=None)["totals"][
                "active"
            ]
            == 1
        )
    finally:
        target.close()


def test_v15_bundle_imports_with_rota_safety_tables_empty(clinic, tmp_path):
    _seed(clinic)
    bundle = transfer.export_bundle(clinic["store"])
    bundle["schema_version"] = 15
    for table in ROUND15_TABLES:
        del bundle["tables"][table]
    target = Store(tmp_path / "old.db")
    try:
        result = transfer.import_bundle(target, ACTOR, bundle)
        for table in ROUND15_TABLES:
            assert result["counts"][table] == 0
    finally:
        target.close()
