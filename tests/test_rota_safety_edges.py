"""rota safety edges: attention, CSV privacy, health/metrics, guards."""

import pytest
from conftest import CHOICES

from casebridge import (
    attention,
    backups,
    csv_import,
    intakes,
    it_access,
    observability,
    onboarding,
    rota,
    safety,
)
from casebridge.errors import NotFoundError, RuleError, ValidationError
from tests.conftest import ACTOR


def _seed_attention(clinic):
    store = clinic["store"]
    # Stale draft rota.
    rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="OLD26",
        title="Old draft",
        starts_on="2026-01-05",
        ends_on="2026-01-06",
    )
    # Onboarding with overdue tasks and probation ending.
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-01-05",
        probation_ends_on="2026-02-01",
        manager_staff_id=clinic["supervisor"]["id"],
    )
    # Critical safety incident awaiting investigation + external flag.
    safety.report_incident(
        store,
        ACTOR,
        reference="HS-900",
        description="Falling shelf in archive room",
        occurred_on="2026-01-10",
        reported_on="2026-01-10",
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="critical",
        kind="injury",
        external_report_required=True,
        location_detail="Archive room B",
    )
    # Stale, unencrypted backup job; second system uncovered.
    system = it_access.add_system(store, ACTOR, name="Case system", category="case_management")
    backups.add_job(
        store,
        ACTOR,
        system_id=system["id"],
        code="NIGHTLY",
        name="Nightly",
        owner_staff_id=clinic["supervisor"]["id"],
    )
    it_access.add_system(store, ACTOR, name="Email archive", category="email")
    return starter


def test_attention_collects_rota_safety(clinic):
    _seed_attention(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-01-25", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"rota", "onboarding", "safety", "backups"} <= areas
    messages = " | ".join(item["message"] for item in report["items"])
    assert "HS-900" in messages
    assert "never succeeded" in messages
    # Descriptions never leak into the attention list.
    assert "Falling shelf" not in messages
    assert "Archive room B" not in messages


def test_csv_exports_hide_sensitive_fields(clinic, tmp_path):
    _seed_attention(clinic)
    store = clinic["store"]
    expectations = {
        "safety_incidents": ("HS-900", "Falling shelf"),
        "onboarding_cases": ("in_progress", "Nia"),
        "backup_jobs": ("NIGHTLY", None),
        "rota_periods": ("OLD26", None),
    }
    for entity, (present, absent) in expectations.items():
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, path)
        text = path.read_text(encoding="utf-8")
        assert present in text, entity
        if absent:
            assert absent not in text, entity
    # Probation summaries and evidence notes stay out.
    case = onboarding.list_cases(store)[0]
    onboarding.complete_task(
        store,
        ACTOR,
        case["tasks"][0]["id"],
        completed_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-06",
        evidence_note="passport copy reference XYZ",
    )
    path = tmp_path / "tasks.csv"
    csv_import.write_csv_export(store, "onboarding_tasks", path)
    assert "XYZ" not in path.read_text(encoding="utf-8")


def test_health_and_metrics_rota_safety(clinic):
    _seed_attention(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 50
    assert health["draft_rota_periods"] == 1
    assert health["open_onboarding_cases"] == 1
    assert health["open_safety_incidents"] == 1
    assert health["safety_external_outstanding"] == 1
    assert health["active_backup_jobs"] == 1
    assert health["backup_jobs_never_succeeded"] == 1
    assert health["systems_without_backup"] == 1
    assert health["counts"]["rota_periods"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_backup_jobs_never_succeeded 1" in metrics
    assert "casebridge_open_safety_incidents 1" in metrics
    assert "HS-900" not in metrics


def test_guards_unknown_and_inactive(clinic):
    store = clinic["store"]
    with pytest.raises(NotFoundError):
        rota.list_shifts(store, period_id=999)
    with pytest.raises(NotFoundError):
        backups.list_jobs(store, system_id=999)
    with pytest.raises(ValidationError):
        safety.list_incidents(store, status="bogus")
    period = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="FEB26",
        title="Feb",
        starts_on="2026-02-02",
        ends_on="2026-02-03",
    )
    ghost = intakes.add_staff(
        store, ACTOR, name="Gone Soon", role="paralegal", languages="en", capacity=20
    )
    intakes.deactivate_staff(store, ACTOR, ghost["id"])
    with pytest.raises(RuleError):
        rota.add_shift(
            store,
            ACTOR,
            max_shift_minutes=960,
            period_id=period["id"],
            staff_id=ghost["id"],
            shift_date="2026-02-02",
            start_minute=540,
            end_minute=1020,
        )
    with pytest.raises(RuleError):
        onboarding.start_onboarding(
            store,
            ACTOR,
            staff_id=ghost["id"],
            start_on="2026-02-02",
            probation_ends_on="2026-05-02",
        )


def test_backup_run_future_and_cross_job_restore(clinic):
    store = clinic["store"]
    system = it_access.add_system(store, ACTOR, name="Docs", category="storage")
    job_a = backups.add_job(store, ACTOR, system_id=system["id"], code="A", name="A")
    job_b = backups.add_job(store, ACTOR, system_id=system["id"], code="B", name="B")
    run = backups.record_run(
        store, ACTOR, job_id=job_a["id"], started_on="2026-01-10", size_bytes=10
    )
    with pytest.raises(RuleError):
        backups.record_restore_test(
            store,
            ACTOR,
            job_id=job_b["id"],
            tested_on="2026-01-11",
            tester_staff_id=clinic["attorney"]["id"],
            run_id=run["id"],
            records_verified=1,
        )
    with pytest.raises(ValidationError):
        backups.record_run(store, ACTOR, job_id=job_a["id"], started_on="2999-01-01", size_bytes=10)
