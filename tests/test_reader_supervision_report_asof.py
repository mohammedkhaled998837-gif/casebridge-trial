"""Past-day supervision report stands on that day.

Hand calculation: Ana's arrangement starts 2026-03-02 with a 30-day
cadence. A session held 2026-03-10 runs 45 minutes, reviews 3
matters and discusses wellbeing, and raises an action due
2026-03-20. Pat has no arrangement until 2026-04-20.

31 March therefore reads: 1 active arrangement (Ana), 1 session
held, 45 minutes, 3 matters, 1 wellbeing session, last held
2026-03-10, next due 2026-04-09 (10 March + 30 days), the
2026-04-12 session still upcoming, not overdue, compliance 10000,
1 open action and that action overdue, Pat unsupervised, and Sue
carrying 1 supervisee.

April then completes the action (10 April), holds the 12 April
session (60 minutes, 5 matters), ends Ana's arrangement
(15 April) and starts Pat's (20 April). 30 April reads: 1 active
arrangement (Pat, next due 2026-05-20), 2 sessions held in total,
105 minutes, 8 matters, 0 open actions, Ana unsupervised. None of
April may rewrite 31 March.
"""

import pytest

from casebridge import intakes, supervision
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_supervision_report_keeps_past_day(clinic):
    store = clinic["store"]
    paralegal = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    arrangement = supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=clinic["attorney"]["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        cadence_days=30,
        starts_on="2026-03-02",
    )
    session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-03-10"
    )
    supervision.transition_session(
        store,
        ACTOR,
        session["id"],
        to_status="held",
        duration_minutes=45,
        matters_reviewed=3,
        wellbeing_discussed=True,
    )
    action = supervision.add_action(
        store, ACTOR, session_id=session["id"], title="Close stale matters", due_on="2026-03-20"
    )
    april_session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on="2026-04-12"
    )

    march = supervision.supervision_report(store, as_of="2026-03-31")
    assert march["active_arrangements"] == 1
    assert march["arrangements"][0]["supervisee_name"] == "Ana Ruiz"
    assert march["arrangements"][0]["status"] == "active"
    assert march["arrangements"][0]["ends_on"] is None
    assert march["arrangements"][0]["sessions_held"] == 1
    assert march["arrangements"][0]["last_held_on"] == "2026-03-10"
    assert march["arrangements"][0]["next_due_on"] == "2026-04-09"
    assert march["arrangements"][0]["next_scheduled_on"] == "2026-04-12"
    assert march["arrangements"][0]["overdue"] is False
    assert march["sessions_held"] == 1
    assert march["supervision_minutes"] == 45
    assert march["matters_reviewed"] == 3
    assert march["wellbeing_discussed_sessions"] == 1
    assert march["open_actions"] == 1
    assert [a["id"] for a in march["overdue_actions"]] == [action["id"]]
    assert [p["id"] for p in march["unsupervised_caseworkers"]] == [paralegal["id"]]
    assert march["supervisor_load"][0]["supervisees"] == 1
    assert march["compliance_bp"] == 10000

    supervision.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="done", on="2026-04-10"
    )
    supervision.transition_session(
        store, ACTOR, april_session["id"], to_status="held", duration_minutes=60, matters_reviewed=5
    )
    supervision.transition_arrangement(
        store, ACTOR, arrangement["id"], to_status="ended", on="2026-04-15"
    )
    supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=paralegal["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        cadence_days=30,
        starts_on="2026-04-20",
    )

    march_again = supervision.supervision_report(store, as_of="2026-03-31")
    # updated_at is a wall-clock stamp, not part of the day's standing.
    for report in (march, march_again):
        for entry in report["arrangements"] + report["overdue_actions"]:
            entry.pop("updated_at")
    assert march_again == march
    open_in_march = supervision.list_actions(store, status="open", as_of="2026-03-31")
    assert [a["id"] for a in open_in_march] == [action["id"]]
    assert open_in_march[0]["completed_on"] is None
    assert open_in_march[0]["evidence"] == ""
    assert supervision.list_actions(store, status="done", as_of="2026-03-31") == []

    april = supervision.supervision_report(store, as_of="2026-04-30")
    assert april["active_arrangements"] == 1
    assert april["arrangements"][0]["supervisee_name"] == "Pat Lee"
    assert april["arrangements"][0]["sessions_held"] == 0
    assert april["arrangements"][0]["last_held_on"] is None
    assert april["arrangements"][0]["next_due_on"] == "2026-05-20"
    assert april["sessions_held"] == 2
    assert april["supervision_minutes"] == 105
    assert april["matters_reviewed"] == 8
    assert april["wellbeing_discussed_sessions"] == 1
    assert april["open_actions"] == 0
    assert [p["id"] for p in april["unsupervised_caseworkers"]] == [clinic["attorney"]["id"]]

    with pytest.raises(ValidationError, match="status must be one of"):
        supervision.list_arrangements(store, status="bogus")
