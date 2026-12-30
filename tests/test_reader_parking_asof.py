"""A parking permit revoked in April still stood in March.

Hand check: one bay, one permit 2026-03-01..2026-03-31, revoked
2026-04-10. As of 2026-03-15 the permit is live, the bay is not
free, and it is not yet expiring (ends 16 days out, horizon 14).
As of 2026-03-20 it is expiring (ends 11 days out). As of
2026-04-09 the revocation has not happened yet, so the permit
reads expired, not revoked. From 2026-04-10 it reads revoked.
"""

from casebridge import parking
from tests.conftest import ACTOR


def test_revoked_permit_stands_as_of_days_before_revocation(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    bay = parking.add_bay(store, ACTOR, code="P1")
    permit = parking.add_permit(
        store,
        ACTOR,
        bay["id"],
        starts_on="2026-03-01",
        ends_on="2026-03-31",
        staff_id=staff,
    )
    parking.revoke_permit(store, ACTOR, permit["id"], reason="left", revoked_on="2026-04-10")

    march = parking.parking_report(store, as_of="2026-03-15")
    assert march["totals"]["live_permits"] == 1
    assert march["totals"]["free_bays"] == 0
    assert march["totals"]["expiring_permits"] == 0
    listed = parking.list_permits(store, as_of="2026-03-15")
    assert listed[0]["status"] == "active"
    assert listed[0]["live"] is True and listed[0]["expired"] is False

    expiring = parking.parking_report(store, as_of="2026-03-20")
    assert expiring["totals"]["expiring_permits"] == 1

    before = parking.list_permits(store, as_of="2026-04-09")
    assert before[0]["status"] == "active"
    assert before[0]["live"] is False and before[0]["expired"] is True

    after = parking.list_permits(store, as_of="2026-04-10")
    assert after[0]["status"] == "revoked"
    assert after[0]["live"] is False and after[0]["expired"] is False
