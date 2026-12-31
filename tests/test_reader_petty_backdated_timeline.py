"""A backdated petty movement must fit every day from its day on.

Hand calculation: limit 10000. A top-up of 10000 on 2026-01-10
leaves 10000 that day, but a spend of 8000 dated 2026-01-05 would
leave 2026-01-05 at -8000, so it is refused and records nothing.
A spend of 8000 on 2026-01-10 itself leaves 2000. The second
test covers the limit side: a backdated top-up that fits today
but pushes an earlier day over the limit is refused too.
"""

import pytest

from casebridge import petty_cash
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def _float(clinic, code, limit=10_000):
    return petty_cash.add_float(
        clinic["store"],
        ACTOR,
        code=code,
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=limit,
        opened_on="2026-01-01",
    )


def test_spend_before_its_top_up_refused(clinic):
    store = clinic["store"]
    petty = _float(clinic, "PC-TL1")
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-01-10",
    )
    with pytest.raises(RuleError, match="2026-01-05"):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=petty["id"],
            kind="spend",
            amount_cents=8_000,
            description="Stamps",
            occurred_on="2026-01-05",
        )
    detail = petty_cash.list_floats(store, as_of="2026-01-31")[0]
    assert detail["balance_cents"] == 10_000
    assert detail["transaction_count"] == 1
    # The same spend on the top-up day itself fits: 10000 - 8000.
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=8_000,
        description="Stamps",
        occurred_on="2026-01-10",
    )
    assert petty_cash.list_floats(store, as_of="2026-01-31")[0]["balance_cents"] == 2_000


def test_backdated_top_up_over_limit_on_later_day_refused(clinic):
    store = clinic["store"]
    petty = _float(clinic, "PC-TL2")
    # 6000 on Jan 10, spend 6000 on Jan 20: today fits a 6000
    # top-up (0 + 6000 <= 10000) but dated Jan 15 it would leave
    # Jan 15..19 at 12000, over the 10000 limit.
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=6_000,
        occurred_on="2026-01-10",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=6_000,
        description="Fares",
        occurred_on="2026-01-20",
    )
    with pytest.raises(RuleError, match="above its limit"):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=petty["id"],
            kind="top_up",
            amount_cents=6_000,
            occurred_on="2026-01-15",
        )
    detail = petty_cash.list_floats(store, as_of="2026-01-31")[0]
    assert detail["balance_cents"] == 0
    assert detail["transaction_count"] == 2
