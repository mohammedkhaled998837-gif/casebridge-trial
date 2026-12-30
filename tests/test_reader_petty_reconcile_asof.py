"""Reader: a petty count is judged on its own counted day.

Hand arithmetic: top-up 100.00 on 2026-03-15, spend 30.00 on
2026-04-10. On 2026-03-31 the float held 10000 cents; the April
spend had not happened yet, so counting 10000 on 2026-03-31 is
balanced with variance 0, not a 3000 variance (money case 8: an
April movement must not rewrite March).
"""

from casebridge import petty_cash
from tests.conftest import ACTOR


def test_reconcile_past_day_ignores_later_movements(clinic):
    store = clinic["store"]
    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PCASOF",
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
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=3_000,
        description="Stamps",
        occurred_on="2026-04-10",
    )

    detail = petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=10_000,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-03-31",
    )
    assert detail["variance_cents"] == 0
    assert detail["unresolved_variances"] == 0
    assert detail["balance_cents"] == 10_000
    rec = detail["reconciliations"][-1]
    assert rec["expected_cents"] == 10_000
    assert rec["status"] == "balanced"

    # A real shortage on that same March day still shows: counting
    # 9500 against the March balance of 10000 is variance -500.
    detail = petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=9_500,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-03-31",
    )
    assert detail["variance_cents"] == -500
    assert detail["unresolved_variances"] == 1
