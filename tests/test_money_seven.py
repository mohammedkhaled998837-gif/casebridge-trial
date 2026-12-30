"""Money-seven: refund month, month boundary and future money dates.

Hand totals: 15.00 refunded in December is not November money;
20.00 received 2026-12-01 is December, not November; a future
30.00 receipt and a future 10.00 petty spend are refused, so the
50.00 float stays 5000.
"""

from datetime import date, timedelta

import pytest

from casebridge import donations, petty_cash
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_money_seven_refund_month_and_future_dates(clinic):
    store = clinic["store"]
    gift = donations.record_donation(
        store, ACTOR, amount_cents=1500, received_on="2026-11-15", reference="M7-A"
    )
    donations.transition_donation(
        store, ACTOR, gift["id"], to_status="refunded", on="2026-12-10", reason="back"
    )
    donations.record_donation(
        store, ACTOR, amount_cents=2000, received_on="2026-12-01", reference="M7-B"
    )
    november = donations.donations_report(store, as_of="2026-11-30", thank_target_days=7)["totals"]
    # November: the 15.00 was still received then; December's 20.00
    # and December's refund are not November movements.
    assert november["received_cents"] == 1500
    assert november["refunded_cents"] == 0
    december = donations.donations_report(store, as_of="2026-12-31", thank_target_days=7)["totals"]
    assert december["received_cents"] == 2000
    assert december["refunded_cents"] == 1500

    future = (date.today() + timedelta(days=30)).isoformat()
    with pytest.raises(ValidationError, match="future"):
        donations.record_donation(
            store, ACTOR, amount_cents=3000, received_on=future, reference="M7-F"
        )
    float_row = petty_cash.add_float(
        store,
        ACTOR,
        code="M7",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=10000,
        opened_on="2026-12-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=float_row["id"],
        kind="top_up",
        amount_cents=5000,
        occurred_on="2026-12-01",
    )
    with pytest.raises(ValidationError, match="future"):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=float_row["id"],
            kind="spend",
            amount_cents=1000,
            occurred_on=future,
            description="future",
        )
    listed = petty_cash.list_floats(store, as_of="2026-11-30")
    assert listed[0]["balance_cents"] == 0
    listed = petty_cash.list_floats(store, as_of="2026-12-31")
    assert listed[0]["balance_cents"] == 5000
