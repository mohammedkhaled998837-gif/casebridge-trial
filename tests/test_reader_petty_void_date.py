"""Voiding a petty transaction records its day (money case 8).

Hand calculation: top-up 10000 on 2026-03-15, spend 3000 on
2026-03-20, so March closes at 7000 with 3000 spent. Voiding
that spend on 2026-04-10 frees April (balance back to 10000)
but March must stay 7000 / 3000 spent: the void had not
happened in March. A future void day, or one before the
transaction, is refused naming voided_on and records nothing.
"""

from datetime import date, timedelta

import pytest

from casebridge import petty_cash
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_petty_void_future_day_refused_and_keeps_earlier_month(clinic):
    store = clinic["store"]
    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PC-VOID",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=20_000,
        opened_on="2026-03-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-03-15",
    )
    detail = petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=3_000,
        description="Stamps",
        occurred_on="2026-03-20",
    )
    spend_id = detail["transactions"][-1]["id"]
    assert petty_cash.list_floats(store, as_of="2026-03-31")[0]["balance_cents"] == 7_000

    with pytest.raises(ValidationError, match="voided_on"):
        petty_cash.void_transaction(
            store,
            ACTOR,
            spend_id,
            reason="Wrong",
            voided_on=(date.today() + timedelta(days=17)).isoformat(),
        )
    with pytest.raises(ValidationError, match="voided_on"):
        petty_cash.void_transaction(store, ACTOR, spend_id, reason="Wrong", voided_on="2026-03-19")
    assert petty_cash.list_floats(store, as_of="2026-03-31")[0]["balance_cents"] == 7_000

    petty_cash.void_transaction(store, ACTOR, spend_id, reason="Wrong", voided_on="2026-04-10")
    march = petty_cash.list_floats(store, as_of="2026-03-31")[0]
    assert march["balance_cents"] == 7_000
    report = petty_cash.petty_report(store, as_of="2026-03-31", days=31, reconcile_stale_days=30)
    assert report["totals"]["balance_cents"] == 7_000
    assert report["totals"]["spend_in_window_cents"] == 3_000
    april = petty_cash.list_floats(store, as_of="2026-04-30")[0]
    assert april["balance_cents"] == 10_000
