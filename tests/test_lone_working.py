"""Lone-working sessions: planning guards, check-ins, escalation."""

import pytest

from casebridge import lone_working
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR

START = "2026-12-02T09:00:00+00:00"
BACK = "2026-12-02T12:00:00+00:00"


def _plan(clinic, **kw):
    defaults = dict(
        staff_id=clinic["attorney"]["id"],
        buddy_staff_id=clinic["supervisor"]["id"],
        kind="home_visit",
        location_detail="SECRET-ADDRESS",
        starts_at=START,
        expected_back_at=BACK,
    )
    defaults.update(kw)
    return lone_working.plan_session(clinic["store"], ACTOR, max_session_hours=16, **defaults)


def test_plan_start_checkin_extend_complete(clinic):
    store = clinic["store"]
    session = _plan(clinic)
    assert session["status"] == "planned"
    started = lone_working.start_session(store, ACTOR, session["id"], at=START)
    assert started["status"] == "active"
    extended = lone_working.check_in(
        store,
        ACTOR,
        session["id"],
        at="2026-12-02T11:00:00+00:00",
        expected_back_at="2026-12-02T13:30:00+00:00",
        max_session_hours=16,
    )
    assert extended["expected_back_at"].startswith("2026-12-02T13:30")
    assert extended["checkins"][-1]["kind"] == "extend"
    done = lone_working.complete_session(
        store, ACTOR, session["id"], at="2026-12-02T13:00:00+00:00"
    )
    assert done["status"] == "completed"
    with pytest.raises(StateError):
        lone_working.check_in(store, ACTOR, session["id"], at="2026-12-02T14:00:00+00:00")


def test_planning_guards(clinic):
    with pytest.raises(ValidationError, match="buddy cannot"):
        _plan(clinic, buddy_staff_id=clinic["attorney"]["id"])
    with pytest.raises(ValidationError, match="max_session_hours=16"):
        _plan(clinic, expected_back_at="2026-12-03T02:00:00+00:00")
    with pytest.raises(ValidationError, match="timezone"):
        _plan(clinic, starts_at="2026-12-02T09:00:00")
    _plan(clinic)
    with pytest.raises(RuleError, match="already has"):
        _plan(
            clinic,
            starts_at="2026-12-02T11:00:00+00:00",
            expected_back_at="2026-12-02T14:00:00+00:00",
        )


def test_overdue_escalation_by_buddy_only(clinic):
    store = clinic["store"]
    session = _plan(clinic)
    lone_working.start_session(store, ACTOR, session["id"], at=START)
    report = lone_working.lone_work_report(store, as_of="2026-12-02T13:00:00+00:00")
    assert report["totals"]["overdue"] == 1
    assert report["overdue"][0]["minutes_overdue"] == 60
    assert "SECRET-ADDRESS" not in str(report)
    with pytest.raises(RuleError, match="not overdue"):
        lone_working.escalate_session(
            store,
            ACTOR,
            session["id"],
            by_staff_id=clinic["supervisor"]["id"],
            at="2026-12-02T11:00:00+00:00",
        )
    escalated = lone_working.escalate_session(
        store,
        ACTOR,
        session["id"],
        by_staff_id=clinic["supervisor"]["id"],
        at="2026-12-02T13:05:00+00:00",
        note="called, no answer",
    )
    assert escalated["escalated"] is True
    with pytest.raises(StateError, match="already escalated"):
        lone_working.escalate_session(
            store,
            ACTOR,
            session["id"],
            by_staff_id=clinic["supervisor"]["id"],
            at="2026-12-02T13:10:00+00:00",
        )
    # A late check-in completing the session clears overdue visibility.
    lone_working.complete_session(store, ACTOR, session["id"], at="2026-12-02T13:20:00+00:00")
    report = lone_working.lone_work_report(store, as_of="2026-12-02T14:00:00+00:00")
    assert report["totals"]["overdue"] == 0
    assert report["totals"]["escalated"] == 1


def test_cancel_only_planned(clinic):
    store = clinic["store"]
    session = _plan(clinic)
    cancelled = lone_working.cancel_session(store, ACTOR, session["id"], reason="visit moved")
    assert cancelled["status"] == "cancelled"
    session2 = _plan(
        clinic, starts_at="2026-12-03T09:00:00+00:00", expected_back_at="2026-12-03T12:00:00+00:00"
    )
    lone_working.start_session(store, ACTOR, session2["id"], at="2026-12-03T09:00:00+00:00")
    with pytest.raises(StateError, match="only a planned"):
        lone_working.cancel_session(store, ACTOR, session2["id"], reason="x")
