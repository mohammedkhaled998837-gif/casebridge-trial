"""The parking status filter matches the as-of day, not today.

Hand check: one permit 2026-03-01..2026-03-31, revoked
2026-04-10. On 2026-03-15 it was active, so the active filter
lists it and the revoked filter does not. On 2026-04-15 the
revocation has happened, so the filters swap.
"""

from casebridge import parking
from tests.conftest import ACTOR


def test_status_filter_uses_as_of_day_status(clinic):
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

    march_active = parking.list_permits(store, status="active", as_of="2026-03-15")
    assert [p["id"] for p in march_active] == [permit["id"]]
    assert parking.list_permits(store, status="revoked", as_of="2026-03-15") == []

    april_revoked = parking.list_permits(store, status="revoked", as_of="2026-04-15")
    assert [p["id"] for p in april_revoked] == [permit["id"]]
    assert parking.list_permits(store, status="active", as_of="2026-04-15") == []
