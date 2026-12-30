"""Appraisals: cycle flow, reviewer rules, objective weights, carry-over."""

import pytest

from casebridge import appraisals
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


@pytest.fixture()
def cycle(clinic):
    store = clinic["store"]
    made = appraisals.add_cycle(
        store,
        ACTOR,
        code="fy26",
        title="FY26 appraisals",
        period_start="2025-04-01",
        period_end="2026-03-31",
        due_on="2026-04-30",
    )
    appraisals.transition_cycle(store, ACTOR, made["id"], to_status="open")
    return {**clinic, "cycle": made}


def schedule(env, staff=None, reviewer=None):
    return appraisals.schedule_appraisal(
        env["store"],
        ACTOR,
        cycle_id=env["cycle"]["id"],
        staff_id=(staff or env["attorney"])["id"],
        reviewer_staff_id=(reviewer or env["supervisor"])["id"],
    )


def test_cycle_dates_and_code_guards(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="period_end"):
        appraisals.add_cycle(
            store,
            ACTOR,
            code="X",
            title="X",
            period_start="2027-01-01",
            period_end="2027-01-01",
            due_on="2027-02-01",
        )
    with pytest.raises(ValidationError, match="due_on"):
        appraisals.add_cycle(
            store,
            ACTOR,
            code="X",
            title="X",
            period_start="2026-01-01",
            period_end="2026-12-31",
            due_on="2026-12-01",
        )


def test_reviewer_rules_and_uniqueness(cycle):
    with pytest.raises(RuleError, match="own appraisal"):
        schedule(cycle, staff=cycle["supervisor"], reviewer=cycle["supervisor"])
    with pytest.raises(RuleError, match="supervisor or coordinator"):
        schedule(cycle, staff=cycle["supervisor"], reviewer=cycle["attorney"])
    made = schedule(cycle)
    assert made["status"] == "scheduled"
    with pytest.raises(RuleError, match="already has an appraisal"):
        schedule(cycle)


def test_full_flow_with_objective_weight_cap(cycle):
    store = cycle["store"]
    appraisal = schedule(cycle)
    appraisals.add_objective(
        store,
        ACTOR,
        appraisal_id=appraisal["id"],
        title="Clear housing backlog",
        measure="waitlist under 20",
        weight_pct=60,
    )
    with pytest.raises(RuleError, match="cap is 100"):
        appraisals.add_objective(
            store, ACTOR, appraisal_id=appraisal["id"], title="Too much", weight_pct=50
        )
    second = appraisals.add_objective(
        store, ACTOR, appraisal_id=appraisal["id"], title="Mentor a volunteer", weight_pct=40
    )
    assert second["weight_total_pct"] == 100
    appraisals.submit_self_review(store, ACTOR, appraisal["id"], on="2026-04-01")
    held = appraisals.hold_appraisal(
        store, ACTOR, appraisal["id"], rating="meets", held_on="2026-04-10", summary="Solid year"
    )
    assert held["status"] == "held"
    with pytest.raises(RuleError, match="still open"):
        appraisals.complete_appraisal(store, ACTOR, appraisal["id"])
    for objective in held["objectives"]:
        appraisals.record_objective_outcome(store, ACTOR, objective["id"], outcome="achieved")
    done = appraisals.complete_appraisal(store, ACTOR, appraisal["id"])
    assert done["status"] == "completed" and done["open_objectives"] == 0


def test_carry_over_to_next_cycle(cycle):
    store = cycle["store"]
    first = schedule(cycle)
    appraisals.add_objective(
        store, ACTOR, appraisal_id=first["id"], title="Digitise intake forms", weight_pct=30
    )
    objective_id = appraisals.list_appraisals(store)[0]["objectives"][0]["id"]
    appraisals.record_objective_outcome(store, ACTOR, objective_id, outcome="carried_over")
    appraisals.hold_appraisal(store, ACTOR, first["id"], rating="developing", held_on="2026-04-10")
    appraisals.complete_appraisal(store, ACTOR, first["id"])

    next_cycle = appraisals.add_cycle(
        store,
        ACTOR,
        code="FY27",
        title="FY27",
        period_start="2026-04-01",
        period_end="2027-03-31",
        due_on="2027-04-30",
    )
    appraisals.transition_cycle(store, ACTOR, next_cycle["id"], to_status="open")
    second = appraisals.schedule_appraisal(
        store,
        ACTOR,
        cycle_id=next_cycle["id"],
        staff_id=cycle["attorney"]["id"],
        reviewer_staff_id=cycle["supervisor"]["id"],
    )
    carried = appraisals.carry_over_objectives(
        store, ACTOR, from_appraisal_id=first["id"], to_appraisal_id=second["id"]
    )
    assert carried["carried_over_copied"] == 1
    assert carried["objectives"][0]["status"] == "open"
    again = appraisals.carry_over_objectives(
        store, ACTOR, from_appraisal_id=first["id"], to_appraisal_id=second["id"]
    )
    assert again["carried_over_copied"] == 0 and again["carried_over_skipped"] == 1


def test_close_cycle_and_report_overdue(cycle):
    store = cycle["store"]
    schedule(cycle)
    with pytest.raises(RuleError, match="unfinished"):
        appraisals.transition_cycle(store, ACTOR, cycle["cycle"]["id"], to_status="closed")
    report = appraisals.appraisals_report(store, as_of="2026-05-15")
    assert report["totals"]["overdue_cycles"] == 1
    assert report["totals"]["unfinished_appraisals"] == 1
    # Supervisor has no appraisal in the open cycle.
    assert report["totals"]["staff_without_appraisal_open_cycles"] == 1
    closed = appraisals.transition_cycle(
        store,
        ACTOR,
        cycle["cycle"]["id"],
        to_status="closed",
        note="reviewer left; remainder rescheduled",
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError, match="closed"):
        schedule(cycle, staff=cycle["supervisor"], reviewer=cycle["attorney"])
