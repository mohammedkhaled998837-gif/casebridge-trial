import pytest

from casebridge import premises
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def make_premises(store):
    return premises.add_premises(
        store,
        ACTOR,
        name="Main office",
        tenure="lease",
        lease_start="2025-01-01",
        lease_end="2027-06-30",
        monthly_cost_cents=150_000,
        rooms=6,
        step_free=True,
    )


def test_premises_duplicate_and_lease_validation(store):
    make_premises(store)
    with pytest.raises(RuleError):
        premises.add_premises(store, ACTOR, name="main office")
    with pytest.raises(RuleError):
        premises.add_premises(
            store, ACTOR, name="Annex", lease_start="2027-01-01", lease_end="2026-01-01"
        )


def test_check_cycle_schedules_follow_up(store):
    site = make_premises(store)
    check = premises.schedule_check(
        store, ACTOR, premises_id=site["id"], kind="fire", due_on="2026-11-01"
    )
    with pytest.raises(RuleError):
        premises.schedule_check(
            store, ACTOR, premises_id=site["id"], kind="fire", due_on="2027-11-01"
        )
    done = premises.complete_check(
        store,
        ACTOR,
        check["id"],
        result="pass",
        done_on="2026-11-05",
        next_due_on="2027-11-05",
        cost_cents=12_000,
    )
    assert done["follow_up_check_id"] is not None
    with pytest.raises(StateError):
        premises.complete_check(store, ACTOR, check["id"], result="pass")


def test_maintenance_lifecycle_and_deactivate_guard(store):
    site = make_premises(store)
    job = premises.report_job(
        store,
        ACTOR,
        premises_id=site["id"],
        title="Boiler fault",
        priority="urgent",
        reported_on="2026-11-01",
        due_on="2026-11-03",
        estimated_cents=40_000,
    )
    with pytest.raises(StateError):
        premises.deactivate_premises(store, ACTOR, site["id"])
    premises.transition_job(store, ACTOR, job["id"], "scheduled")
    done = premises.transition_job(
        store, ACTOR, job["id"], "done", on="2026-11-02", actual_cents=38_500
    )
    assert done["completed_on"] == "2026-11-02" and done["actual_cents"] == 38_500
    with pytest.raises(StateError):
        premises.transition_job(store, ACTOR, job["id"], "cancelled")
    assert premises.deactivate_premises(store, ACTOR, site["id"])["active"] == 0


def test_facilities_report(store):
    site = make_premises(store)
    premises.schedule_check(
        store, ACTOR, premises_id=site["id"], kind="electrical", due_on="2026-11-01"
    )
    premises.schedule_check(store, ACTOR, premises_id=site["id"], kind="gas", due_on="2026-12-20")
    premises.report_job(
        store,
        ACTOR,
        premises_id=site["id"],
        title="Leak",
        reported_on="2026-11-01",
        due_on="2026-11-10",
    )
    report = premises.facilities_report(store, as_of="2026-12-01")
    assert report["monthly_cost_cents"] == 150_000
    assert len(report["overdue_checks"]) == 1
    assert len(report["checks_due_30d"]) == 1
    assert len(report["overdue_jobs"]) == 1
    assert len(report["leases_ending_180d"]) == 0  # ends 2027-06-30, >180d away
    report = premises.facilities_report(store, as_of="2027-02-01")
    assert len(report["leases_ending_180d"]) == 1


def test_completed_check_and_job_preserve_earlier_queue(store, desk_on):
    desk_on("2026-11-30")
    site = make_premises(store)
    assert not premises.facilities_report(store)["overdue_jobs"]
    check = premises.schedule_check(
        store, ACTOR, premises_id=site["id"], kind="fire", due_on="2026-11-29"
    )
    job = premises.report_job(
        store,
        ACTOR,
        premises_id=site["id"],
        title="Leak",
        reported_on="2026-11-20",
        due_on="2026-11-28",
    )
    before = premises.facilities_report(store)
    assert len(before["overdue_checks"]) == len(before["overdue_jobs"]) == 1
    desk_on("2026-12-11")
    premises.complete_check(
        store, ACTOR, check["id"], result="pass", next_due_on="2026-12-20", cost_cents=12000
    )
    premises.transition_job(store, ACTOR, job["id"], status="done", actual_cents=5000)
    assert premises.facilities_report(store, as_of="2026-11-30") == before
    assert not premises.facilities_report(store)["overdue_jobs"]
    assert not premises.facilities_report(store)["overdue_checks"]
