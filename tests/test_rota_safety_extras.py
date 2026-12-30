"""rota safety extras: rota clone, standard reviews, trend, prune report."""

import pytest

from casebridge import backups, intakes, it_access, onboarding, rota, safety
from casebridge.errors import RuleError, ValidationError
from tests.conftest import ACTOR


def test_clone_period_offsets_and_rechecks(clinic):
    store = clinic["store"]
    period = rota.add_period(
        store,
        ACTOR,
        max_period_days=92,
        code="JAN26",
        title="January",
        starts_on="2026-01-05",
        ends_on="2026-01-06",
    )
    for day in ("2026-01-05", "2026-01-06"):
        rota.add_shift(
            store,
            ACTOR,
            max_shift_minutes=960,
            period_id=period["id"],
            staff_id=clinic["attorney"]["id"],
            shift_date=day,
            start_minute=540,
            end_minute=1020,
        )
    clone = rota.clone_period(
        store,
        ACTOR,
        period["id"],
        code="FEB26",
        starts_on="2026-02-02",
        max_period_days=92,
        max_shift_minutes=960,
    )
    assert clone["status"] == "draft" and clone["ends_on"] == "2026-02-03"
    assert [s["shift_date"] for s in clone["shifts"]] == ["2026-02-02", "2026-02-03"]
    with pytest.raises(ValidationError):  # same start date
        rota.clone_period(
            store,
            ACTOR,
            period["id"],
            code="JAN26B",
            starts_on="2026-01-05",
            max_period_days=92,
            max_shift_minutes=960,
        )
    with pytest.raises(RuleError):  # overlapping team period
        rota.clone_period(
            store,
            ACTOR,
            period["id"],
            code="JAN26C",
            starts_on="2026-01-06",
            max_period_days=92,
            max_shift_minutes=960,
        )


def test_schedule_standard_reviews_idempotent(clinic):
    store = clinic["store"]
    starter = intakes.add_staff(
        store, ACTOR, name="Nia New", role="paralegal", languages="en", capacity=20
    )
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-02-02",
        probation_ends_on="2026-05-02",
        buddy_staff_id=clinic["attorney"]["id"],
        manager_staff_id=clinic["supervisor"]["id"],
    )
    case = onboarding.schedule_standard_reviews(
        store, ACTOR, case_id=case["id"], reviewer_staff_id=clinic["supervisor"]["id"]
    )
    kinds = [(r["kind"], r["due_on"]) for r in case["reviews"]]
    assert kinds == [("day_30", "2026-03-04"), ("day_60", "2026-04-03"), ("final", "2026-04-25")]
    again = onboarding.schedule_standard_reviews(
        store, ACTOR, case_id=case["id"], reviewer_staff_id=clinic["supervisor"]["id"]
    )
    assert len(again["reviews"]) == 3


def test_schedule_standard_reviews_short_probation(clinic):
    store = clinic["store"]
    starter = intakes.add_staff(
        store, ACTOR, name="Sam Short", role="paralegal", languages="en", capacity=20
    )
    case = onboarding.start_onboarding(
        store,
        ACTOR,
        staff_id=starter["id"],
        start_on="2026-02-02",
        probation_ends_on="2026-03-04",
        manager_staff_id=clinic["supervisor"]["id"],
    )
    case = onboarding.schedule_standard_reviews(
        store, ACTOR, case_id=case["id"], reviewer_staff_id=clinic["supervisor"]["id"]
    )
    assert [r["kind"] for r in case["reviews"]] == ["final"]


def test_safety_monthly_trend(clinic):
    store = clinic["store"]
    for ref, occurred, kind in (
        ("HS-1", "2026-01-05", "near_miss"),
        ("HS-2", "2026-01-20", "injury"),
        ("HS-3", "2026-02-02", "near_miss"),
    ):
        safety.report_incident(
            store,
            ACTOR,
            reference=ref,
            description="something happened",
            occurred_on=occurred,
            reported_on=occurred,
            reported_by_staff_id=clinic["attorney"]["id"],
            kind=kind,
        )
    report = safety.safety_report(
        store,
        as_of="2026-02-10",
        critical_triage_days=None,
        high_triage_days=None,
        medium_triage_days=None,
        low_triage_days=None,
    )
    assert report["monthly_trend"] == {
        "2026-01": {"total": 2, "near_miss": 1, "injury": 1},
        "2026-02": {"total": 1, "near_miss": 1, "injury": 0},
    }
    assert report["near_miss_share_pct"] == 67


def test_prune_report(clinic):
    store = clinic["store"]
    system = it_access.add_system(store, ACTOR, name="Case system", category="case_management")
    job = backups.add_job(
        store, ACTOR, system_id=system["id"], code="NIGHTLY", name="Nightly", retention_days=30
    )
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2025-11-01", size_bytes=1000)
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2025-11-15", size_bytes=2000)
    backups.record_run(store, ACTOR, job_id=job["id"], started_on="2026-01-10", size_bytes=4000)
    report = backups.prune_report(store, as_of="2026-01-15")
    assert report["totals"] == {"jobs": 1, "eligible_runs": 2, "reclaimable_bytes": 3000}
    assert report["jobs"][0]["oldest_started_on"] == "2025-11-01"
