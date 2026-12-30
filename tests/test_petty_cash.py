"""Petty cash floats, derived balance and reconciliation rules."""

import pytest

from casebridge import petty_cash
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _float(clinic, limit=20_000):
    return petty_cash.add_float(
        clinic["store"],
        ACTOR,
        code="PC1",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=limit,
        opened_on="2026-12-01",
    )


def test_balance_top_up_spend_refund_and_limits(clinic):
    petty = _float(clinic)
    store = clinic["store"]
    with pytest.raises(RuleError):
        petty_cash.record_transaction(
            store, ACTOR, float_id=petty["id"], kind="top_up", amount_cents=20_001
        )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=15_000,
        occurred_on="2026-12-01",
    )
    with pytest.raises(RuleError):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=petty["id"],
            kind="spend",
            amount_cents=15_001,
            description="Too much",
        )
    with pytest.raises(ValidationError):
        petty_cash.record_transaction(
            store, ACTOR, float_id=petty["id"], kind="spend", amount_cents=100
        )
    detail = petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=2_500,
        category="postage",
        description="Stamps",
        receipt_ref="R-1",
        occurred_on="2026-12-02",
        staff_id=clinic["attorney"]["id"],
    )
    assert detail["balance_cents"] == 12_500
    detail = petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="refund",
        amount_cents=500,
        occurred_on="2026-12-03",
    )
    assert detail["balance_cents"] == 13_000


def test_reconciliation_variance_and_close_gates(clinic):
    petty = _float(clinic)
    store = clinic["store"]
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-12-01",
    )
    with pytest.raises(RuleError):
        petty_cash.reconcile_float(
            store,
            ACTOR,
            float_id=petty["id"],
            counted_cents=10_000,
            counter_staff_id=clinic["attorney"]["id"],
        )
    detail = petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=9_800,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-12-05",
    )
    assert detail["variance_cents"] == -200
    assert detail["unresolved_variances"] == 1
    with pytest.raises(RuleError):
        petty_cash.close_float(store, ACTOR, petty["id"])
    petty_cash.resolve_variance(
        store, ACTOR, detail["reconciliation_id"], resolution_note="Receipt found", on="2026-12-06"
    )
    with pytest.raises(StateError):
        petty_cash.resolve_variance(
            store, ACTOR, detail["reconciliation_id"], resolution_note="Again"
        )
    report = petty_cash.petty_report(store, as_of="2026-12-20", reconcile_stale_days=10)
    assert report["totals"]["balance_cents"] == 10_000
    assert report["totals"]["unresolved_variances"] == 0


def test_void_and_close(clinic):
    petty = _float(clinic)
    store = clinic["store"]
    detail = petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=5_000,
        occurred_on="2026-12-01",
    )
    top_up_id = detail["transactions"][0]["id"]
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="spend",
        amount_cents=5_000,
        description="Banked",
        occurred_on="2026-12-02",
        receipt_ref="R-9",
    )
    with pytest.raises(RuleError):
        petty_cash.void_transaction(store, ACTOR, top_up_id, reason="Mistake")
    closed = petty_cash.close_float(store, ACTOR, petty["id"], on="2026-12-03")
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        petty_cash.record_transaction(
            store, ACTOR, float_id=petty["id"], kind="top_up", amount_cents=100
        )
    assert petty_cash.list_floats(store, status="closed")[0]["code"] == "PC1"


def test_reconcile_stale_target_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    petty = petty_cash.add_float(
        store,
        ACTOR,
        code="PC-STALE",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=20_000,
        opened_on="2026-10-01",
    )
    petty_cash.record_transaction(
        store,
        ACTOR,
        float_id=petty["id"],
        kind="top_up",
        amount_cents=10_000,
        occurred_on="2026-10-02",
    )
    detail = petty_cash.reconcile_float(
        store,
        ACTOR,
        float_id=petty["id"],
        counted_cents=10_000,
        counter_staff_id=clinic["supervisor"]["id"],
        counted_on="2026-11-01",
    )
    # Detail has no clinic target, so a reconciled float is not assessed
    # there; it must not silently use an invented 30 days.
    assert detail["reconciliation_stale"] is None
    # 2026-11-01 -> 2026-12-20 is 49 days by hand.
    report = petty_cash.petty_report(store, as_of="2026-12-20", reconcile_stale_days=10)
    assert report["reconcile_stale_days"] == 10
    assert report["totals"]["stale_reconciliations"] == 1
    assert report["floats"][0]["days_since_reconciled"] == 49
    for target in (49, 60):
        report = petty_cash.petty_report(store, as_of="2026-12-20", reconcile_stale_days=target)
        assert report["totals"]["stale_reconciliations"] == 0
    unassessed = petty_cash.petty_report(store, as_of="2026-12-20", reconcile_stale_days=None)
    assert unassessed["reconcile_stale_days"] is None
    assert unassessed["totals"]["stale_reconciliations"] is None
    assert unassessed["floats"][0]["reconciliation_stale"] is None
    for bad in (-1, True, "10"):
        with pytest.raises(ValidationError, match="reconcile_stale_days"):
            petty_cash.petty_report(store, as_of="2026-12-20", reconcile_stale_days=bad)
