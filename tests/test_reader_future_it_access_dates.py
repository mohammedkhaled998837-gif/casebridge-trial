"""Future-dated IT access steps are refused by field name.

Hand calculation: a system with 2 licence seats starts with 2 free.
A grant dated 17 days ahead must record nothing, so active grants
stay 0 and seats free stay 2. A grant today expiring in 10 days is
1 active grant and 1 seat free; an expiry sweep dated 17 days ahead
must not expire it today, and a revocation, system transition,
review decision, review completion, and deprovisioning sweep dated
17 days ahead must all be refused and record nothing. The same
steps dated today record once: revoking the grant leaves 0 active
grants and 2 seats free. Licence renewal and grant expiry dates
stay future plans.
"""

from datetime import date, timedelta

import pytest
from conftest import ACTOR

from casebridge import intakes, it_access
from casebridge.errors import ValidationError


def test_future_it_access_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    system = it_access.add_system(
        store,
        ACTOR,
        name="Case Manager Pro",
        category="case_management",
        owner_staff_id=clinic["supervisor"]["id"],
        criticality="critical",
        licence_seats=2,
        licence_renewal_on=(today + timedelta(days=180)).isoformat(),
        annual_cost_cents=120_000,
    )
    assert system["seats_free"] == 2

    with pytest.raises(ValidationError, match="granted_on cannot be in the future"):
        it_access.grant_access(
            store,
            ACTOR,
            system_id=system["id"],
            staff_id=clinic["attorney"]["id"],
            granted_on=future,
            granted_by_staff_id=clinic["supervisor"]["id"],
            expires_on=(today + timedelta(days=30)).isoformat(),
        )
    detail = it_access.list_systems(store)[0]
    assert detail["active_grants"] == 0 and detail["seats_free"] == 2
    assert it_access.list_grants(store) == []

    grant = it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on=today.isoformat(),
        granted_by_staff_id=clinic["supervisor"]["id"],
        expires_on=(today + timedelta(days=10)).isoformat(),
    )
    detail = it_access.list_systems(store)[0]
    assert detail["active_grants"] == 1 and detail["seats_free"] == 1

    with pytest.raises(ValidationError, match="as_of cannot be in the future"):
        it_access.expire_grants(store, ACTOR, as_of=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        it_access.revoke_access(store, ACTOR, grant["id"], reason="left", on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        it_access.transition_system(store, ACTOR, system["id"], to_status="retiring", on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        it_access.deprovision_staff(
            store, ACTOR, staff_id=clinic["attorney"]["id"], reason="left", on=future
        )
    grants = it_access.list_grants(store)
    assert len(grants) == 1 and grants[0]["status"] == "active"
    assert it_access.list_systems(store)[0]["status"] == "active"

    reviewer = intakes.add_staff(
        store, ACTOR, name="Rae Kim", role="paralegal", languages="en", capacity=20
    )
    review = it_access.create_review(
        store,
        ACTOR,
        system_id=system["id"],
        reviewer_staff_id=reviewer["id"],
        due_on=(today + timedelta(days=14)).isoformat(),
    )
    item_id = review["items"][0]["id"]
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        it_access.decide_review_item(store, ACTOR, item_id, decision="keep", on=future)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        it_access.resolve_review(store, ACTOR, review["id"], to_status="completed", on=future)
    decided = it_access.decide_review_item(
        store, ACTOR, item_id, decision="keep", on=today.isoformat()
    )
    assert decided["items"][0]["decision"] == "keep"
    resolved = it_access.resolve_review(
        store, ACTOR, review["id"], to_status="completed", on=today.isoformat()
    )
    assert resolved["status"] == "completed"

    revoked = it_access.revoke_access(
        store, ACTOR, grant["id"], reason="left", on=today.isoformat()
    )
    assert revoked["status"] == "revoked" and revoked["revoked_on"] == today.isoformat()
    detail = it_access.list_systems(store)[0]
    assert detail["active_grants"] == 0 and detail["seats_free"] == 2

    other = intakes.add_staff(
        store, ACTOR, name="Kim Ray", role="intake_worker", languages="en", capacity=20
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=other["id"],
        granted_on=today.isoformat(),
        granted_by_staff_id=clinic["supervisor"]["id"],
    )
    swept = it_access.deprovision_staff(
        store, ACTOR, staff_id=other["id"], reason="left", on=today.isoformat()
    )
    assert swept["revoked"] == 1
    moved = it_access.transition_system(
        store, ACTOR, system["id"], to_status="retiring", on=today.isoformat()
    )
    assert moved["status"] == "retiring"
