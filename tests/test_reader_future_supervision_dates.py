"""Future-dated supervision movements are refused by name.

Hand calculation: arrangement started 60 days ago, cadence 30, no
held session, so it is overdue today (due 30 days ago). A session
scheduled 17 days ahead marked held today would clear that overdue
entry and add 60 minutes / 4 matters for supervision that has not
happened; every future movement below must instead be refused with
zero recording, and the same movements today record exactly once.
"""

from datetime import date, timedelta

import pytest

from casebridge import supervision
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_supervision_movements_refused(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    arrangement = supervision.create_arrangement(
        store,
        ACTOR,
        supervisee_staff_id=clinic["attorney"]["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        cadence_days=30,
        starts_on=(today - timedelta(days=60)).isoformat(),
    )
    report = supervision.supervision_report(store)
    assert len(report["overdue"]) == 1
    assert report["sessions_held"] == 0

    session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on=future
    )
    with pytest.raises(ValidationError, match="scheduled_on cannot be in the future"):
        supervision.transition_session(
            store, ACTOR, session["id"], to_status="held", duration_minutes=60, matters_reviewed=4
        )
    with pytest.raises(ValidationError, match="scheduled_on cannot be in the future"):
        supervision.transition_session(store, ACTOR, session["id"], to_status="no_show")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        supervision.transition_arrangement(
            store, ACTOR, arrangement["id"], to_status="paused", on=future
        )
    report = supervision.supervision_report(store)
    # The scheduled future session itself clears the overdue flag as a
    # plan; the refused movements recorded no held supervision at all.
    assert report["sessions_held"] == 0
    assert report["supervision_minutes"] == 0
    assert report["matters_reviewed"] == 0
    assert supervision.list_arrangements(store, status="active")[0]["id"] == arrangement["id"]

    # Cancelling the future session is a plan change and stays allowed.
    cancelled = supervision.transition_session(
        store, ACTOR, session["id"], to_status="cancelled", cancel_reason="court hearing"
    )
    assert cancelled["status"] == "cancelled"

    # The same movements today record once: 60 minutes, 4 matters.
    today_session = supervision.schedule_session(
        store, ACTOR, arrangement_id=arrangement["id"], scheduled_on=today.isoformat()
    )
    with pytest.raises(ValidationError, match="held_on cannot be in the future"):
        supervision.transition_session(
            store, ACTOR, today_session["id"], to_status="held", held_on=future, duration_minutes=60
        )
    held = supervision.transition_session(
        store, ACTOR, today_session["id"], to_status="held", duration_minutes=60, matters_reviewed=4
    )
    assert held["held_on"] == today.isoformat()
    action = supervision.add_action(
        store,
        ACTOR,
        session_id=today_session["id"],
        title="Close stale matters",
        due_on=(today + timedelta(days=7)).isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        supervision.transition_action(
            store, ACTOR, action["id"], to_status="done", evidence="closed", on=future
        )
    assert supervision.list_actions(store, status="open")[0]["id"] == action["id"]
    done = supervision.transition_action(
        store, ACTOR, action["id"], to_status="done", evidence="closed"
    )
    assert done["completed_on"] == today.isoformat()
    report = supervision.supervision_report(store)
    assert report["sessions_held"] == 1
    assert report["supervision_minutes"] == 60
    assert report["matters_reviewed"] == 4
    assert report["overdue"] == []
