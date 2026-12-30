"""Future-dated lone-working steps are refused by field name.

Hand calculation: a session that started 5 hours ago and was
expected back 2 hours ago is overdue by 120 minutes today. Before
the fix, starting, checking in, escalating and completing it with a
moment 17 days ahead were all accepted, so the overdue count fell
from 1 to 0 today for steps that had not happened; cancelling a
planned session with a future moment was accepted too. After the
fix each step is refused naming ``at``, nothing is recorded, the
session stays overdue, and the same steps now record once.
Planning a session ahead stays a legitimate plan.
"""

from datetime import datetime, timedelta, timezone

import pytest

from casebridge import lone_working
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_lone_working_steps_refused_by_name(clinic):
    store = clinic["store"]
    now = datetime.now(timezone.utc)
    future = (now + timedelta(days=17)).isoformat()
    session = lone_working.plan_session(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        kind="home_visit",
        location_detail="home visit",
        starts_at=(now - timedelta(hours=5)).isoformat(),
        expected_back_at=(now - timedelta(hours=2)).isoformat(),
        max_session_hours=16,
    )
    report = lone_working.lone_work_report(store)
    assert report["totals"]["overdue"] == 1
    assert report["overdue"][0]["minutes_overdue"] >= 120

    steps = [
        lambda: lone_working.start_session(store, ACTOR, session["id"], at=future),
        lambda: lone_working.check_in(store, ACTOR, session["id"], at=future),
        lambda: lone_working.escalate_session(
            store, ACTOR, session["id"], by_staff_id=clinic["supervisor"]["id"], at=future
        ),
        lambda: lone_working.complete_session(store, ACTOR, session["id"], at=future),
    ]
    for step in steps:
        with pytest.raises(ValidationError, match="at cannot be in the future"):
            step()

    # Nothing recorded: still planned, overdue, no check-ins.
    report = lone_working.lone_work_report(store)
    assert report["totals"]["overdue"] == 1
    assert report["totals"]["completed"] == 0
    assert report["totals"]["escalated"] == 0
    detail = lone_working.list_sessions(store)[0]
    assert detail["status"] == "planned"
    assert detail["checkin_count"] == 0

    # The same steps now record once and clear the overdue board.
    lone_working.start_session(store, ACTOR, session["id"])
    lone_working.escalate_session(
        store, ACTOR, session["id"], by_staff_id=clinic["supervisor"]["id"]
    )
    done = lone_working.complete_session(store, ACTOR, session["id"])
    assert done["status"] == "completed"
    assert done["checkin_count"] == 3
    report = lone_working.lone_work_report(store)
    assert report["totals"]["overdue"] == 0
    assert report["totals"]["escalated"] == 1

    # Planning ahead stays legitimate; cancelling it with a future
    # moment is refused, cancelling it now records once.
    planned = lone_working.plan_session(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        kind="court",
        location_detail="court",
        starts_at=(now + timedelta(days=1)).isoformat(),
        expected_back_at=(now + timedelta(days=1, hours=2)).isoformat(),
        max_session_hours=16,
    )
    with pytest.raises(ValidationError, match="at cannot be in the future"):
        lone_working.cancel_session(store, ACTOR, planned["id"], reason="moved", at=future)
    cancelled = lone_working.cancel_session(store, ACTOR, planned["id"], reason="moved")
    assert cancelled["status"] == "cancelled"
