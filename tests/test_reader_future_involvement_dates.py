"""Future-dated involvement movements must be refused by name.

Hand calculation: a panel of 4 active members has quorum 2. A meeting
scheduled 17 days ahead with 2 attending must stay ``scheduled`` today
when marked held; a recommendation proposed 17 days ahead must not be
recorded, and deciding one 17 days ahead must leave it ``proposed``
with no ``decided_on``; a member leaving 17 days ahead stays ``active``
with no ``left_on``. The same movements dated today record once:
meeting ``held`` today, recommendation decided today, member ``left``
today. Scheduling and due dates ahead remain legitimate plans.
"""

from datetime import date, timedelta

import pytest

from casebridge import involvement, involvement_actions
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()
TODAY = date.today().isoformat()


def test_future_involvement_movements_refused_by_name(clinic):
    store = clinic["store"]
    panel = involvement.create_panel(store, ACTOR, name="Voices", starts_on="2026-01-01")
    members = []
    for name in ("Jo", "Kim", "Pat", "Rue"):
        member = involvement.add_member(
            store, ACTOR, panel_id=panel["id"], display_name=name, consent_to_contact=True
        )
        members.append(
            involvement.transition_member(
                store, ACTOR, member["id"], to_status="active", on="2026-01-02"
            )
        )
    involvement.transition_panel(store, ACTOR, panel["id"], to_status="active")

    meeting = involvement.schedule_meeting(store, ACTOR, panel_id=panel["id"], scheduled_on=FUTURE)
    for member in members[:2]:
        involvement.record_attendance(
            store, ACTOR, meeting_id=meeting["id"], member_id=member["id"]
        )
    with pytest.raises(ValidationError, match="held_on cannot be in the future"):
        involvement.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    listed = involvement.list_meetings(store, panel_id=panel["id"])
    assert [m["status"] for m in listed] == ["scheduled"]
    assert listed[0]["held_on"] is None

    with pytest.raises(ValidationError, match="proposed_on cannot be in the future"):
        involvement_actions.add_recommendation(
            store, ACTOR, panel_id=panel["id"], title="Evening", proposed_on=FUTURE
        )
    rec = involvement_actions.add_recommendation(
        store, ACTOR, panel_id=panel["id"], title="Evening", proposed_on=TODAY
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        involvement_actions.transition_recommendation(
            store, ACTOR, rec["id"], to_status="rejected", response="no", on=FUTURE
        )
    recs = involvement_actions.list_recommendations(store, panel_id=panel["id"])
    assert len(recs) == 1
    assert recs[0]["status"] == "proposed"
    assert recs[0]["decided_on"] is None

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        involvement.transition_member(store, ACTOR, members[3]["id"], to_status="left", on=FUTURE)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        involvement.transition_panel(store, ACTOR, panel["id"], to_status="paused", on=FUTURE)

    decided = involvement_actions.transition_recommendation(
        store, ACTOR, rec["id"], to_status="rejected", response="no", on=TODAY
    )
    assert decided["status"] == "rejected"
    assert decided["decided_on"] == TODAY
    left = involvement.transition_member(store, ACTOR, members[3]["id"], to_status="left", on=TODAY)
    assert left["status"] == "left"
    assert left["left_on"] == TODAY
