"""A grant payment received after the as-of day has not arrived yet.

Hand calculation: one instalment of 75.00 (7,500 cents) due
2026-12-10, received 2026-12-20. Looking back at 2026-12-15 the money
had not arrived: received must read 0, outstanding 7,500, and the
instalment is 1 overdue (due 5 days earlier). At 2026-12-20 it reads
received 7,500, outstanding 0, overdue 0.
"""

from casebridge import funding
from tests.conftest import ACTOR


def test_payment_received_after_as_of_day_is_not_received_yet(clinic):
    store = clinic["store"]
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
        funder="City Foundation",
        amount_cents=20_000,
        currency="EGP",
        reference="CF-2026-9",
        applied_on="2026-11-01",
        starts_on="2026-12-01",
        ends_on="2027-11-30",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    payment = funding.schedule_payment(
        store, ACTOR, grant["id"], amount_cents=7_500, due_on="2026-12-10"
    )
    funding.receive_payment(store, ACTOR, payment["id"], received_on="2026-12-20")

    before = funding.list_payments(store, grant["id"], as_of="2026-12-15")
    assert before[0]["received_on"] is None
    assert before[0]["overdue"] is True
    detail_before = funding.get_grant(store, grant["id"], as_of="2026-12-15")
    assert detail_before["payments_received_cents"] == 0
    assert detail_before["payments_outstanding_cents"] == 7_500
    assert detail_before["payments_overdue"] == 1

    after = funding.list_payments(store, grant["id"], as_of="2026-12-20")
    assert after[0]["received_on"] == "2026-12-20"
    assert after[0]["overdue"] is False
    detail_after = funding.get_grant(store, grant["id"], as_of="2026-12-20")
    assert detail_after["payments_received_cents"] == 7_500
    assert detail_after["payments_outstanding_cents"] == 0
    assert detail_after["payments_overdue"] == 0
