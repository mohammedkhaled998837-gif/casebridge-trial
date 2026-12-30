"""Reader: petty float lifecycle dates that happened cannot be future.

Hand arithmetic: top-up 150.00 on 2026-12-01, spend 25.00 on
2026-12-02 leaves 12500 cents. Opening, reconciling, resolving a
variance, or closing dated after today must be refused by field name
and leave that balance and status untouched (money-seven case 3).
"""

from datetime import date, timedelta

import pytest

from casebridge import petty_cash
from casebridge.errors import ValidationError
from tests.conftest import ACTOR

TOMORROW = (date.today() + timedelta(days=30)).isoformat()


def test_petty_lifecycle_future_dates_refused(clinic):
    store = clinic["store"]
    attorney = clinic["attorney"]["id"]
    supervisor = clinic["supervisor"]["id"]

    with pytest.raises(ValidationError, match="opened_on cannot be in the future"):
        petty_cash.add_float(
            store,
            ACTOR,
            code="PCF",
            custodian_staff_id=attorney,
            limit_cents=20_000,
            opened_on=TOMORROW,
        )

    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PCF",
        custodian_staff_id=attorney,
        limit_cents=20_000,
        opened_on="2026-12-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=15_000,
        occurred_on="2026-12-01",
    )
    detail = petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=2_500,
        description="Stamps",
        occurred_on="2026-12-02",
    )
    assert detail["balance_cents"] == 12_500

    with pytest.raises(ValidationError, match="counted_on cannot be in the future"):
        petty_cash.reconcile_float(
            store,
            ACTOR,
            float_id=petty["id"],
            counted_cents=12_400,
            counter_staff_id=supervisor,
            counted_on=TOMORROW,
        )

    rec = petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=12_400,
        counter_staff_id=supervisor,
        counted_on="2026-12-03",
    )
    assert rec["variance_cents"] == -100

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        petty_cash.resolve_variance(
            store, ACTOR, rec["reconciliation_id"], resolution_note="Coin miscount", on=TOMORROW
        )
    petty_cash.resolve_variance(
        store, ACTOR, rec["reconciliation_id"], resolution_note="Coin miscount", on="2026-12-04"
    )

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        petty_cash.close_float(store, ACTOR, petty["id"], on=TOMORROW)
    active = petty_cash.list_floats(store, status="active")
    assert [row["code"] for row in active] == ["PCF"]
    assert active[0]["balance_cents"] == 12_500
