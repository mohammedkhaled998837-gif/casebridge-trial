"""Future-dated parking permit revocation refused by name.

Hand calculation: one bay with a permit running from 30 days ago to
60 days ahead is live today, so live_permits is 1 and free_bays is
0. A revocation dated 17 days ahead must record nothing: the permit
stays active and live and the bay stays taken. Revoking today then
succeeds once, leaving live_permits 0 and free_bays 1.
"""

from datetime import date, timedelta

import pytest

from casebridge import parking
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_permit_revocation_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    bay = parking.add_bay(store, ACTOR, code="B1")
    permit = parking.add_permit(
        store,
        ACTOR,
        bay["id"],
        starts_on=(today - timedelta(days=30)).isoformat(),
        ends_on=(today + timedelta(days=60)).isoformat(),
        staff_id=clinic["attorney"]["id"],
    )
    totals = parking.parking_report(store)["totals"]
    assert totals["live_permits"] == 1
    assert totals["free_bays"] == 0
    future = (today + timedelta(days=17)).isoformat()
    with pytest.raises(ValidationError, match="revoked_on cannot be in the future"):
        parking.revoke_permit(store, ACTOR, permit["id"], reason="left", revoked_on=future)
    listed = parking.list_permits(store, bay_id=bay["id"])
    assert listed[0]["status"] == "active"
    assert listed[0]["revoked_on"] is None
    assert listed[0]["live"] is True
    totals = parking.parking_report(store)["totals"]
    assert totals["live_permits"] == 1
    assert totals["free_bays"] == 0
    revoked = parking.revoke_permit(
        store, ACTOR, permit["id"], reason="left", revoked_on=today.isoformat()
    )
    assert revoked["status"] == "revoked"
    assert revoked["revoked_on"] == today.isoformat()
    totals = parking.parking_report(store)["totals"]
    assert totals["live_permits"] == 0
    assert totals["free_bays"] == 1
