"""Reader defect: safeguarding steps cannot predate the report.

Hand check: a concern reported 2026-03-10, due 2026-03-17, cannot
have been referred externally on 2026-03-05 (five days earlier) or
closed on 2026-03-08 (two days earlier), and it cannot close on
2026-03-11 if the external referral happened on 2026-03-12. Each
refusal names its field and records nothing. The same steps in
their real order -- referral 2026-03-12, closure 2026-03-13 --
record exactly once.
"""

import pytest

from casebridge import safeguarding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_safeguarding_referral_and_closure_cannot_predate_report(clinic):
    store = clinic["store"]
    sup = clinic["supervisor"]["id"]
    incident = safeguarding.log_incident(
        store,
        ACTOR,
        as_staff_id=sup,
        category="adult_at_risk",
        summary="Concern raised at session",
        reported_on="2026-03-10",
        severity="high",
        due_on="2026-03-17",
    )

    with pytest.raises(
        ValidationError, match="external_referral_on 2026-03-05 is before reported_on 2026-03-10"
    ):
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="triaged",
            assigned_to=sup,
            external_referral_on="2026-03-05",
        )
    with pytest.raises(
        ValidationError, match="closed_on 2026-03-08 is before reported_on 2026-03-10"
    ):
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="closed",
            outcome="no_further_action",
            closed_on="2026-03-08",
        )
    with pytest.raises(
        ValidationError, match="closed_on 2026-03-11 is before external_referral_on 2026-03-12"
    ):
        safeguarding.transition_incident(
            store,
            ACTOR,
            incident["id"],
            as_staff_id=sup,
            to_status="closed",
            outcome="referred_external",
            external_referral_on="2026-03-12",
            closed_on="2026-03-11",
        )

    row = store.conn.execute(
        "SELECT status, assigned_to, external_referral, external_referral_on, closed_on"
        " FROM safeguarding_incidents WHERE id = ?",
        (incident["id"],),
    ).fetchone()
    assert row["status"] == "reported"
    assert row["assigned_to"] is None
    assert row["external_referral"] == 0
    assert row["external_referral_on"] is None
    assert row["closed_on"] is None

    closed = safeguarding.transition_incident(
        store,
        ACTOR,
        incident["id"],
        as_staff_id=sup,
        to_status="closed",
        outcome="referred_external",
        external_referral_on="2026-03-12",
        closed_on="2026-03-13",
    )
    assert closed["status"] == "closed"
    assert closed["external_referral_on"] == "2026-03-12"
    assert closed["closed_on"] == "2026-03-13"
