"""A bank reference must not count twice under another spelling.

Hand calculation: the grant is 150.00 (15,000 cents). One payment of
75.00 (7,500 cents) is recorded. Repeating that same bank reference
with only the case of a non-ASCII letter changed, or with an invisible
zero-width space copied into it, is still the same 75.00 payment, so
the recorded total must stay 7,500 cents, never become 15,000.
"""

import pytest

from casebridge import funding
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def _active_grant(store, *, funder="City Foundation", reference="CF-2026-1"):
    programme = funding.add_programme(
        store,
        ACTOR,
        name="Housing Clinic",
        issue_area="housing",
        description="Weekly housing advice sessions",
    )
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder=funder,
        amount_cents=15_000,
        currency="EGP",
        reference=reference,
        applied_on="2026-11-01",
        starts_on="2026-12-01",
        ends_on="2027-11-30",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    return funding.transition_grant(store, ACTOR, grant["id"], to_status="active")


def test_schedule_refuses_same_reference_with_non_ascii_case_change(clinic):
    store = clinic["store"]
    grant = _active_grant(store)
    funding.schedule_payment(
        store, ACTOR, grant["id"], amount_cents=7_500, due_on="2026-12-15", reference="Ä-75"
    )

    with pytest.raises(RuleError, match="already recorded"):
        funding.schedule_payment(
            store,
            ACTOR,
            grant["id"],
            amount_cents=7_500,
            due_on="2026-12-15",
            reference="ä\u200b-75",
        )

    payments = funding.list_payments(store, grant["id"], as_of="2026-12-15")
    assert [payment["amount_cents"] for payment in payments] == [7_500]


def test_receive_refuses_same_reference_with_non_ascii_case_change(clinic):
    store = clinic["store"]
    grant = _active_grant(store)
    first = funding.schedule_payment(
        store, ACTOR, grant["id"], amount_cents=7_500, due_on="2026-12-01", reference="Ä-75"
    )
    second = funding.schedule_payment(
        store, ACTOR, grant["id"], amount_cents=7_500, due_on="2026-12-02"
    )
    funding.receive_payment(store, ACTOR, first["id"], received_on="2026-12-01")

    with pytest.raises(RuleError, match="already received"):
        funding.receive_payment(
            store, ACTOR, second["id"], received_on="2026-12-02", reference="ä\u200b-75"
        )

    payments = funding.list_payments(store, grant["id"], as_of="2026-12-02")
    assert sum(payment["amount_cents"] for payment in payments if payment["received_on"]) == 7_500


def test_grant_refuses_same_funder_and_reference_with_non_ascii_case_change(clinic):
    store = clinic["store"]
    programme = funding.add_programme(
        store,
        ACTOR,
        name="Housing Clinic",
        issue_area="housing",
        description="Weekly housing advice sessions",
    )
    funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="München Stiftung",
        amount_cents=15_000,
        currency="EGP",
        reference="Ä-75",
    )

    with pytest.raises(RuleError, match="already recorded"):
        funding.add_grant(
            store,
            ACTOR,
            programme_id=programme["id"],
            funder="münchen stiftung",
            amount_cents=15_000,
            currency="EGP",
            reference="ä\u200b-75",
        )
