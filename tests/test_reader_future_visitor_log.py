"""Future-dated visitor sign-in/out must be refused by field name.

Hand calculation: a visitor who signed in 45 minutes ago and signs
out now was on site exactly 45 minutes. Naming a moment 17 days
ahead for either step must record nothing: the refused sign-in
leaves the rollcall empty and the badge free, and the refused
sign-out leaves the visitor on site. The expected departure stays
a plan and may be ahead.
"""

from datetime import datetime, timedelta, timezone

import pytest

from casebridge import visitor_log
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_sign_in_and_out_refused_by_name(clinic):
    store = clinic["store"]
    now = datetime.now(timezone.utc)
    future = (now + timedelta(days=17)).isoformat(timespec="seconds")
    with pytest.raises(ValidationError, match="signed_in_at cannot be in the future"):
        visitor_log.sign_in(
            store,
            ACTOR,
            host_staff_id=clinic["attorney"]["id"],
            visitor_name="Jo Visitor",
            badge_code="B1",
            signed_in_at=future,
        )
    assert visitor_log.visitor_report(store)["totals"]["on_site"] == 0
    # The refused sign-in held no badge: the same badge signs in now,
    # with an expected departure ahead as a legitimate plan.
    signed_in = now - timedelta(minutes=45)
    visit = visitor_log.sign_in(
        store,
        ACTOR,
        host_staff_id=clinic["attorney"]["id"],
        visitor_name="Jo Visitor",
        badge_code="B1",
        signed_in_at=signed_in.isoformat(timespec="seconds"),
        expected_out_at=(now + timedelta(hours=2)).isoformat(timespec="seconds"),
    )
    assert visit["status"] == "on_site"
    with pytest.raises(ValidationError, match="at cannot be in the future"):
        visitor_log.sign_out(store, ACTOR, visit["id"], at=future)
    assert visitor_log.visitor_report(store)["totals"]["on_site"] == 1
    out = visitor_log.sign_out(store, ACTOR, visit["id"], at=now.isoformat(timespec="seconds"))
    assert out["status"] == "signed_out"
    assert out["minutes_on_site"] == 45
