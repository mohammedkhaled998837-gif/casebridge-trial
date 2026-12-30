"""Reader defect (money-seven case 3): safeguarding steps that already
happened cannot be dated tomorrow.

Hand check: a concern reported 2026-12-20 with the clinic-chosen due
date 2026-12-27 is 7 days to respond. A report, an external referral
or a closure dated 17 days after today must be refused by field name
with nothing recorded, while the same steps on past dates record
exactly. The due date itself is a plan and stays legal in the future.
"""

from datetime import date, timedelta

import pytest

from casebridge import safeguarding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

FUTURE = (date.today() + timedelta(days=17)).isoformat()


def test_future_safeguarding_steps_refused_by_name(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        safeguarding.log_incident(
            store,
            ACTOR,
            as_staff_id=sup,
            category="adult_at_risk",
            summary="Concern raised at session",
            reported_on=FUTURE,
            severity="high",
            due_on="2027-01-27",
        )
    count = store.conn.execute("SELECT COUNT(*) AS n FROM safeguarding_incidents").fetchone()["n"]
    assert count == 0

    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="adult_at_risk",
        summary="Concern raised at session",
        reported_on="2026-12-20",
        severity="high",
        due_on="2026-12-27",
    )
    assert incident["due_on"] == "2026-12-27"

    with pytest.raises(ValidationError, match="external_referral_on cannot be in the future"):
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="triaged",
            assigned_to=sup,
            external_referral_on=FUTURE,
        )
    with pytest.raises(ValidationError, match="closed_on cannot be in the future"):
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="closed",
            outcome="referred_external",
            external_referral_on="2026-12-22",
            closed_on=FUTURE,
        )
    row = store.conn.execute(
        "SELECT status, external_referral, external_referral_on, closed_on"
        " FROM safeguarding_incidents WHERE id = ?",
        (incident["id"],),
    ).fetchone()
    assert (row["status"], row["external_referral"]) == ("reported", 0)
    assert row["external_referral_on"] is None
    assert row["closed_on"] is None

    closed = safeguarding.transition_incident(
        store,
        ACTOR,
        incident["id"],
        as_staff_id=sup,
        to_status="closed",
        outcome="referred_external",
        external_referral_on="2026-12-22",
        closed_on="2026-12-23",
    )
    assert closed["status"] == "closed"
    assert closed["external_referral_on"] == "2026-12-22"
    assert closed["closed_on"] == "2026-12-23"
