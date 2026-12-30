import pytest

from casebridge import strategy
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def make_plan(store):
    return strategy.create_plan(
        store,
        ACTOR,
        title="2027-29 plan",
        period_start="2027-01-01",
        period_end="2029-12-31",
        mission="Access for all",
    )


def test_plan_lifecycle_requires_objective_and_single_active(store):
    plan = make_plan(store)
    with pytest.raises(RuleError):
        strategy.transition_plan(store, ACTOR, plan["id"], "active")
    strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="Cut wait times")
    active = strategy.transition_plan(store, ACTOR, plan["id"], "active", on="2026-12-15")
    assert active["approved_on"] == "2026-12-15"
    other = make_plan(store)
    strategy.add_objective(store, ACTOR, plan_id=other["id"], title="Other")
    with pytest.raises(RuleError):
        strategy.transition_plan(store, ACTOR, other["id"], "active")
    with pytest.raises(StateError):
        strategy.transition_plan(store, ACTOR, plan["id"], "draft")
    strategy.transition_plan(store, ACTOR, plan["id"], "completed")
    with pytest.raises(StateError):
        strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="Late")


def test_plan_period_validated(store):
    with pytest.raises(ValidationError):
        strategy.create_plan(
            store, ACTOR, title="x", period_start="2027-02-01", period_end="2027-01-01"
        )


def test_objective_progress_rules(store):
    plan = make_plan(store)
    obj = strategy.add_objective(
        store, ACTOR, plan_id=plan["id"], title="Digital access", theme="digital"
    )
    with pytest.raises(RuleError):
        strategy.update_objective(store, ACTOR, obj["id"], progress_pct=100)
    updated = strategy.update_objective(store, ACTOR, obj["id"], status="achieved")
    assert updated["progress_pct"] == 100
    with pytest.raises(ValidationError):
        strategy.update_objective(store, ACTOR, obj["id"], progress_pct=101)


def test_kpi_attainment_both_directions_and_overlap(store):
    plan = make_plan(store)
    obj = strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="Access")
    higher = strategy.add_kpi(
        store,
        ACTOR,
        name="Sessions held",
        target_value=100,
        objective_id=obj["id"],
        baseline_value=60,
    )
    lower = strategy.add_kpi(
        store, ACTOR, name="Wait days", target_value=10, direction="lower", unit="days"
    )
    assert strategy.list_kpis(store)[0]["rag"] == "no_data"
    strategy.record_measurement(
        store,
        ACTOR,
        kpi_id=higher["id"],
        period_start="2026-01-01",
        period_end="2026-03-31",
        value=85,
    )
    strategy.record_measurement(
        store,
        ACTOR,
        kpi_id=lower["id"],
        period_start="2026-01-01",
        period_end="2026-03-31",
        value=20,
    )
    views = {k["name"]: k for k in strategy.list_kpis(store)}
    assert views["Sessions held"]["attainment_pct"] == 85.0
    assert views["Sessions held"]["rag"] == "amber"
    assert views["Wait days"]["attainment_pct"] == 50.0
    assert views["Wait days"]["rag"] == "red"
    with pytest.raises(RuleError):
        strategy.record_measurement(
            store,
            ACTOR,
            kpi_id=higher["id"],
            period_start="2026-03-01",
            period_end="2026-05-31",
            value=90,
        )
    strategy.retire_kpi(store, ACTOR, higher["id"])
    with pytest.raises(StateError):
        strategy.record_measurement(
            store,
            ACTOR,
            kpi_id=higher["id"],
            period_start="2026-04-01",
            period_end="2026-06-30",
            value=90,
        )


def test_strategy_report_rollup(store):
    assert strategy.strategy_report(store)["plan"] is None
    plan = make_plan(store)
    a = strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="A")
    strategy.add_objective(store, ACTOR, plan_id=plan["id"], title="B")
    strategy.update_objective(store, ACTOR, a["id"], status="on_track", progress_pct=50)
    strategy.transition_plan(store, ACTOR, plan["id"], "active")
    report = strategy.strategy_report(store)
    assert report["plan"]["mean_progress_pct"] == 25.0
    assert report["plan"]["objective_count"] == 2
