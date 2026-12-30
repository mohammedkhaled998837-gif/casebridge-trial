"""A CPD activity, decision or goal resolution dated tomorrow is refused.

Those steps already happened, so their minutes and status cannot move
today. The requirement period and the goal due date stay plans and may
be in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import cpd
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_cpd_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    req = cpd.add_requirement(
        store,
        ACTOR,
        role="attorney",
        title="Attorney CPD",
        starts_on="2026-01-01",
        ends_on=(today + timedelta(days=365)).isoformat(),
        required_minutes=600,
    )
    with pytest.raises(ValidationError, match="occurred_on cannot be in the future"):
        cpd.log_activity(
            store,
            ACTOR,
            staff_id=clinic["attorney"]["id"],
            title="Future seminar",
            occurred_on=future,
            minutes=300,
            evidence_ref="cert-1",
            requirement_id=req["id"],
        )
    progress = cpd.list_requirements(store, role="attorney")[0]["staff_progress"][0]
    assert progress["pending_minutes"] == 0
    assert progress["verified_minutes"] == 0

    activity = cpd.log_activity(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Housing update seminar",
        occurred_on=today.isoformat(),
        minutes=300,
        evidence_ref="cert-1",
        requirement_id=req["id"],
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        cpd.decide_activity(
            store,
            ACTOR,
            activity["id"],
            decision="verified",
            verified_by_staff_id=clinic["supervisor"]["id"],
            on=future,
        )
    progress = cpd.list_requirements(store, role="attorney")[0]["staff_progress"][0]
    assert progress["pending_minutes"] == 300
    assert progress["verified_minutes"] == 0
    assert progress["remaining_minutes"] == 600

    verified = cpd.decide_activity(
        store,
        ACTOR,
        activity["id"],
        decision="verified",
        verified_by_staff_id=clinic["supervisor"]["id"],
        on=today.isoformat(),
    )
    assert verified["status"] == "verified"
    progress = cpd.list_requirements(store, role="attorney")[0]["staff_progress"][0]
    assert progress["verified_minutes"] == 300
    assert progress["remaining_minutes"] == 300
    assert progress["pct"] == 50.0

    goal = cpd.add_goal(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        title="Shadow a tribunal hearing",
        due_on=future,
        supervisor_staff_id=clinic["supervisor"]["id"],
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        cpd.resolve_goal(store, ACTOR, goal["id"], status="achieved", evidence="Done", on=future)
    assert cpd.list_goals(store, status="open")[0]["id"] == goal["id"]
    resolved = cpd.resolve_goal(
        store, ACTOR, goal["id"], status="achieved", evidence="Done", on=today.isoformat()
    )
    assert resolved["status"] == "achieved"
