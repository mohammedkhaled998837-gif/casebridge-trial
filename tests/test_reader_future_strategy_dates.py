"""Future-dated strategy steps must not move today's board.

Hand calculation: KPI target 100, a measurement of 85 for a period
that ended 30 days ago is 85.0% attainment (amber). A measurement
of 100 for a period ending 17 days from now must be refused by
field name and leave attainment at 85.0; activating or completing
the plan 17 days from now must likewise be refused and leave the
plan draft, then active once activated today. The objective due
date 17 days ahead stays a legitimate plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import strategy
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def test_future_plan_transition_and_measurement_refused_by_name(store):
    plan = strategy.create_plan(
        store,
        ACTOR,
        title="Plan",
        period_start=(TODAY - timedelta(days=30)).isoformat(),
        period_end=(TODAY + timedelta(days=700)).isoformat(),
    )
    objective = strategy.add_objective(
        store, ACTOR, plan_id=plan["id"], title="Access", due_on=FUTURE
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        strategy.transition_plan(store, ACTOR, plan["id"], "active", on=FUTURE)
    listed = strategy.list_plans(store)
    assert listed[0]["status"] == "draft"
    assert listed[0]["approved_on"] is None

    kpi = strategy.add_kpi(
        store, ACTOR, name="Sessions", target_value=100, objective_id=objective["id"]
    )
    strategy.record_measurement(
        store,
        ACTOR,
        kpi_id=kpi["id"],
        period_start=(TODAY - timedelta(days=60)).isoformat(),
        period_end=(TODAY - timedelta(days=30)).isoformat(),
        value=85,
    )
    with pytest.raises(ValidationError, match="period_end cannot be in the future"):
        strategy.record_measurement(
            store,
            ACTOR,
            kpi_id=kpi["id"],
            period_start=(TODAY + timedelta(days=1)).isoformat(),
            period_end=FUTURE,
            value=100,
        )
    view = strategy.list_kpis(store)[0]
    assert view["attainment_pct"] == 85.0
    assert view["rag"] == "amber"
    assert view["latest_period_end"] == (TODAY - timedelta(days=30)).isoformat()

    active = strategy.transition_plan(store, ACTOR, plan["id"], "active", on=TODAY.isoformat())
    assert active["approved_on"] == TODAY.isoformat()
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        strategy.transition_plan(store, ACTOR, plan["id"], "completed", on=FUTURE)
    assert strategy.strategy_report(store)["plan"]["status"] == "active"

    strategy.record_measurement(
        store,
        ACTOR,
        kpi_id=kpi["id"],
        period_start=(TODAY - timedelta(days=29)).isoformat(),
        period_end=TODAY.isoformat(),
        value=90,
    )
    assert strategy.list_kpis(store)[0]["attainment_pct"] == 90.0
    completed = strategy.transition_plan(
        store, ACTOR, plan["id"], "completed", on=TODAY.isoformat()
    )
    assert completed["status"] == "completed"
