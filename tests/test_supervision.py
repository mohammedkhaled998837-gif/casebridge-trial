"""Casework supervision arrangements, sessions, actions, report."""

import pytest

from casebridge import intakes, supervision
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def _arrangement(clinic, **kwargs):
    defaults = {
        "supervisee_staff_id": clinic["attorney"]["id"],
        "supervisor_staff_id": clinic["supervisor"]["id"],
        "cadence_days": 30,
        "starts_on": "2026-01-01",
    }
    defaults.update(kwargs)
    return supervision.create_arrangement(clinic["store"], ACTOR, **defaults)


def test_arrangement_rules(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError, match="themselves"):
        _arrangement(clinic, supervisor_staff_id=clinic["attorney"]["id"])
    paralegal = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    with pytest.raises(RuleError, match="supervisor/coordinator"):
        supervision.create_arrangement(
            store,
            ACTOR,
            supervisee_staff_id=clinic["attorney"]["id"],
            supervisor_staff_id=paralegal["id"],
        )
    arrangement = _arrangement(clinic)
    with pytest.raises(RuleError, match="already has active"):
        _arrangement(clinic)
    supervision.transition_arrangement(store, ACTOR, arrangement["id"], to_status="paused")
    resumed = supervision.transition_arrangement(
        store, ACTOR, arrangement["id"], to_status="active"
    )
    assert resumed["status"] == "active"
    listed = supervision.list_arrangements(store, status="active")
    assert listed[0]["supervisee_name"] == "Ana Ruiz"
    assert listed[0]["supervisor_name"] == "Sue Park"


def test_session_lifecycle_and_actions(clinic):
    store = clinic["store"]
    arrangement = _arrangement(clinic)
    session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-01-15"
    )
    with pytest.raises(RuleError, match="already scheduled"):
        supervision.schedule_session(
            store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-01-15"
        )
    with pytest.raises(StateError, match="held session"):
        supervision.add_action(store, ACTOR, session_id=session["id"], title="Too soon")
    with pytest.raises(RuleError, match="duration"):
        supervision.transition_session(store, ACTOR, session["id"], to_status="held")
    held = supervision.transition_session(
        store,
        ACTOR,
        session["id"],
        to_status="held",
        duration_minutes=60,
        matters_reviewed=4,
        wellbeing_discussed=True,
        summary="Caseload and deadlines reviewed.",
    )
    assert held["held_on"] == "2026-01-15"
    action = supervision.add_action(
        store, ACTOR, session_id=session["id"], title="Close stale matters", due_on="2026-01-20"
    )
    assert action["owner_staff_id"] == clinic["attorney"]["id"]
    with pytest.raises(RuleError, match="open supervision action"):
        supervision.transition_arrangement(store, ACTOR, arrangement["id"], to_status="ended")
    with pytest.raises(RuleError, match="evidence"):
        supervision.transition_action(store, ACTOR, action["id"], to_status="done")
    with pytest.raises(RuleError, match="new due_on"):
        supervision.transition_action(store, ACTOR, action["id"], to_status="deferred")
    supervision.transition_action(
        store, ACTOR, action["id"], to_status="deferred", due_on="2026-02-01"
    )
    done = supervision.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="three matters closed"
    )
    assert done["status"] == "done"
    ended = supervision.transition_arrangement(
        store, ACTOR, arrangement["id"], to_status="ended", on="2026-02-15"
    )
    assert ended["ends_on"] == "2026-02-15"
    with pytest.raises(StateError):
        supervision.schedule_session(
            store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-03-01"
        )


def test_cancel_requires_reason(clinic):
    store = clinic["store"]
    arrangement = _arrangement(clinic)
    session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-01-15"
    )
    with pytest.raises(RuleError, match="reason"):
        supervision.transition_session(store, ACTOR, session["id"], to_status="cancelled")
    cancelled = supervision.transition_session(
        store, ACTOR, session["id"], to_status="cancelled", cancel_reason="court hearing"
    )
    assert cancelled["status"] == "cancelled"


def test_supervision_report_overdue_and_unsupervised(clinic):
    store = clinic["store"]
    arrangement = _arrangement(clinic)
    session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-01-10"
    )
    supervision.transition_session(
        store, ACTOR, session["id"], to_status="held", duration_minutes=45, matters_reviewed=3
    )
    paralegal = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    report = supervision.supervision_report(store, as_of="2026-03-01")
    assert report["active_arrangements"] == 1
    assert report["overdue"][0]["supervisee_name"] == "Ana Ruiz"
    assert report["overdue"][0]["next_due_on"] == "2026-02-09"
    assert report["overdue"][0]["days_overdue"] == 20
    assert [p["id"] for p in report["unsupervised_caseworkers"]] == [paralegal["id"]]
    assert report["supervisor_load"][0]["supervisees"] == 1
    assert report["sessions_held"] == 1
    assert report["supervision_minutes"] == 45
    assert report["compliance_bp"] == 0
    # Scheduling the next session clears overdue.
    supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-03-05"
    )
    report2 = supervision.supervision_report(store, as_of="2026-03-01")
    assert report2["overdue"] == []
    assert report2["compliance_bp"] == 10000
