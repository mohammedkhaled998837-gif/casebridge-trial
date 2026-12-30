"""Future-dated pro bono steps are refused by field name.

Hand calculation: a member who joined 10 days ago is offered a
placement the same day, accepts it, and completes it today with
450 minutes. Completed hours are exactly 450, once. Dating the
joining, the offer, the acceptance, the completion or the member
leaving 17 days in the future must record nothing: those steps
already happened, so completed hours cannot land in today's
totals for work dated tomorrow (money-seven case 3, applied to
quantities).
"""

from datetime import date, timedelta

import pytest

from casebridge import probono
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_matter

FUTURE = (date.today() + timedelta(days=17)).isoformat()
PAST = (date.today() - timedelta(days=10)).isoformat()


def test_future_probono_steps_refused_by_name(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)

    with pytest.raises(ValidationError, match="joined_on cannot be in the future"):
        probono.add_member(
            store, ACTOR, full_name="Future Join", issue_areas="housing", joined_on=FUTURE
        )
    assert probono.list_members(store) == []

    member = probono.add_member(
        store,
        ACTOR,
        full_name="Real Member",
        issue_areas="housing",
        languages="en",
        capacity=2,
        joined_on=PAST,
    )
    with pytest.raises(ValidationError, match="offered_on cannot be in the future"):
        probono.offer_placement(
            store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on=FUTURE
        )
    assert probono.list_placements(store) == []

    placement = probono.offer_placement(
        store, ACTOR, member_id=member["id"], matter_id=matter["id"], offered_on=PAST
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        probono.resolve_placement(store, ACTOR, placement["id"], to_status="accepted", on=FUTURE)
    assert probono.list_placements(store)[0]["status"] == "offered"
    assert probono.list_placements(store)[0]["responded_on"] is None

    probono.resolve_placement(store, ACTOR, placement["id"], to_status="accepted", on=PAST)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        probono.resolve_placement(
            store, ACTOR, placement["id"], to_status="completed", on=FUTURE, hours_minutes=450
        )
    assert probono.list_placements(store)[0]["status"] == "accepted"
    assert probono.list_members(store)[0]["completed_hours_minutes"] == 0

    done = probono.resolve_placement(
        store, ACTOR, placement["id"], to_status="completed", hours_minutes=450
    )
    assert done["completed_on"] == date.today().isoformat()
    assert probono.list_members(store)[0]["completed_hours_minutes"] == 450

    leaver = probono.add_member(
        store, ACTOR, full_name="Leaver", issue_areas="housing", joined_on=PAST
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        probono.transition_member(store, ACTOR, leaver["id"], to_status="left", on=FUTURE)
    left = probono.transition_member(store, ACTOR, leaver["id"], to_status="left")
    assert left["left_on"] == date.today().isoformat()
