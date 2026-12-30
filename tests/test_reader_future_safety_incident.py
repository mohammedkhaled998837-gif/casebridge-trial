"""Future-dated safety incident steps must be refused by name.

Hand calculation: an incident reported 10 days ago with a corrective
action due 3 days ago is open with 1 overdue action and its flagged
external report outstanding today. Dating the incident, the external
report, the action completion or the closure 17 days ahead must
record nothing and leave those counts standing. Doing the same steps
today closes it with days_open exactly 10 (today minus 10 days ago).
The action due date itself is a plan and may stay in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import safety
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()
PAST = (TODAY - timedelta(days=10)).isoformat()


def _report(clinic, reference, occurred_on, reported_on, **kwargs):
    return safety.report_incident(
        clinic["store"],
        ACTOR,
        reference=reference,
        description="Wet floor by the entrance",
        occurred_on=occurred_on,
        reported_on=reported_on,
        reported_by_staff_id=clinic["attorney"]["id"],
        severity="medium",
        external_report_required=True,
        **kwargs,
    )


def test_future_safety_steps_refused_by_name(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="occurred_on cannot be in the future"):
        _report(clinic, "HS-F1", FUTURE, FUTURE)
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        _report(clinic, "HS-F2", PAST, FUTURE)

    incident = _report(clinic, "HS-1", PAST, PAST)
    safety.assign_investigator(
        store, ACTOR, incident["id"], investigator_staff_id=clinic["supervisor"]["id"]
    )
    detail = safety.add_action(
        store,
        ACTOR,
        incident_id=incident["id"],
        title="Buy wet-floor signs",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on=(TODAY - timedelta(days=3)).isoformat(),
    )
    assert detail["open_actions"] == 1 and detail["overdue_actions"] == 1
    assert detail["external_report_outstanding"] is True
    action_id = detail["actions"][0]["id"]

    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        safety.record_external_report(store, ACTOR, incident["id"], reported_on=FUTURE)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        safety.complete_action(store, ACTOR, action_id, on=FUTURE, completion_note="done")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        safety.transition_incident(
            store, ACTOR, incident["id"], to_status="closed", on=FUTURE, closure_note="done"
        )

    report = safety.safety_report(
        store,
        critical_triage_days=None,
        high_triage_days=None,
        medium_triage_days=None,
        low_triage_days=None,
    )
    assert report["totals"]["incidents"] == 1
    assert report["totals"]["open"] == 1 and report["totals"]["closed"] == 0
    assert report["totals"]["overdue_actions"] == 1
    assert report["totals"]["external_outstanding"] == 1

    # The same steps today record once and close at exactly 10 days.
    safety.record_external_report(store, ACTOR, incident["id"], reported_on=TODAY.isoformat())
    safety.complete_action(store, ACTOR, action_id, on=TODAY.isoformat(), completion_note="done")
    closed = safety.transition_incident(
        store, ACTOR, incident["id"], to_status="closed", on=TODAY.isoformat(), closure_note="done"
    )
    assert closed["status"] == "closed"
    assert closed["closed_on"] == TODAY.isoformat()
    assert closed["days_open"] == 10
    assert closed["open_actions"] == 0
