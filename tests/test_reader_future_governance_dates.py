"""Future-dated governance steps are refused by field name.

Hand check: an appointment, a held meeting, and an implemented
decision are steps that already happened. Dating any of them 17 days
ahead must record nothing: zero board members from the refused
appointment, the future meeting stays scheduled with one present
recorded in advance, and the decision stays approved. The same steps
dated today record once; scheduling the meeting and the decision due
date ahead stay legitimate plans.
"""

from datetime import date, timedelta

import pytest

from casebridge import governance
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_governance_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = today + timedelta(days=17)

    with pytest.raises(ValidationError, match="appointed_on cannot be in the future"):
        governance.add_board_member(
            store, ACTOR, full_name="Future Chair", role="chair", appointed_on=future.isoformat()
        )
    assert governance.list_board_members(store) == []

    chair = governance.add_board_member(
        store, ACTOR, full_name="Pat Chair", role="chair", appointed_on=today.isoformat()
    )
    meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="Board",
        starts_at=f"{future.isoformat()}T18:00:00+00:00",
        ends_at=f"{future.isoformat()}T20:00:00+00:00",
        quorum_required=1,
    )
    governance.record_attendance(store, ACTOR, meeting["id"], board_member_id=chair["id"])
    with pytest.raises(ValidationError, match="starts_at cannot be in the future"):
        governance.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    assert governance.get_meeting(store, meeting["id"])["status"] == "scheduled"

    today_meeting = governance.schedule_meeting(
        store,
        ACTOR,
        title="Board yesterday",
        starts_at=f"{(today - timedelta(days=1)).isoformat()}T18:00:00+00:00",
        ends_at=f"{(today - timedelta(days=1)).isoformat()}T20:00:00+00:00",
        quorum_required=1,
    )
    governance.record_attendance(store, ACTOR, today_meeting["id"], board_member_id=chair["id"])
    held = governance.transition_meeting(store, ACTOR, today_meeting["id"], to_status="held")
    assert held["status"] == "held" and held["present_count"] == 1

    decision = governance.record_decision(
        store,
        ACTOR,
        today_meeting["id"],
        title="Open outreach",
        owner_board_member_id=chair["id"],
        due_on=(today + timedelta(days=30)).isoformat(),
    )
    with pytest.raises(ValidationError, match="implemented_on cannot be in the future"):
        governance.implement_decision(
            store, ACTOR, decision["id"], implemented_on=future.isoformat()
        )
    assert governance.list_decisions(store, status="approved")[0]["id"] == decision["id"]

    done = governance.implement_decision(
        store, ACTOR, decision["id"], implemented_on=today.isoformat()
    )
    assert done["status"] == "implemented" and done["implemented_on"] == today.isoformat()
