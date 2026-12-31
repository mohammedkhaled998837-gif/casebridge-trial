"""Two months of postings. All amounts here are integer minor units."""

import pytest

from casebridge import funder_figures, funder_packs, funding, petty_cash, transfer
from casebridge.errors import RuleError
from casebridge.store import Store
from tests.conftest import ACTOR

NOV = "2026-11-30"
BUY = "2026-11-20"
DEC = "2026-12-11"


def _grant(store):
    programme = funding.add_programme(store, ACTOR, name="Housing", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="Fund",
        currency="USD",
        amount_cents=1_200_000,
        applied_on="2026-11-02",
        starts_on="2026-11-02",
        ends_on="2027-10-31",
    )["id"]
    for status in ("awarded", "active"):
        funding.transition_grant(store, ACTOR, grant, to_status=status)
    for category, budget, cost in (("staff", 750_000, 125_000), ("supplies", 450_000, 33_333)):
        funding.set_budget_line(store, ACTOR, grant, category=category, allocated_cents=budget)
        funding.add_expense(
            store,
            ACTOR,
            grant,
            category=category,
            amount_cents=cost,
            spent_on=BUY,
            description=category,
        )
    return grant


def _petty(clinic):
    store = clinic["store"]
    float_id = petty_cash.add_float(
        store,
        ACTOR,
        code="DESK",
        custodian_staff_id=clinic["attorney"]["id"],
        limit_cents=20_000,
        opened_on="2026-11-02",
    )["id"]
    for kind, amount, day, what in (
        ("top_up", 15_000, "2026-11-03", ""),
        ("spend", 2_345, "2026-11-10", "postage"),
        ("spend", 750, BUY, "pens"),
    ):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=float_id,
            kind=kind,
            occurred_on=day,
            amount_cents=amount,
            description=what,
        )
    return float_id


def _costs(store, day):
    grant = funding.funding_report(
        store, as_of=day, overspend_margin_percent=14, ending_within_days=14
    )["programmes"][0]["grants"][0]
    petty = petty_cash.petty_report(store, as_of=day, reconcile_stale_days=14)["floats"][0]
    return grant["spent_cents"], petty["balance_cents"], grant["overspend_risk"]


def _pack_spend(store, grant, start, end):
    pack = funder_packs.create_pack(
        store, ACTOR, grant_id=grant, title=start, period_start=start, period_end=end
    )
    funder_figures.collect_figures(store, ACTOR, pack["id"])
    figures = funder_figures.list_figures(store, pack_id=pack["id"])
    return next(r["value"] for r in figures if r["key"] == "grant_spend_cents")


@pytest.mark.parametrize("manual", [False, True])
def test_corrections_keep_purchase_and_post_only_the_difference(clinic, desk_on, tmp_path, manual):
    desk_on(NOV)
    store = clinic["store"]
    grant = _grant(store)
    cash = _petty(clinic)
    # 1250 + 333.33 = 1583.33, 150 - 23.45 - 7.50 = 119.05.
    assert _costs(store, NOV) == (158333, 11905, False)
    desk_on(DEC)
    if manual:
        funding.void_expense(store, ACTOR, 1, reason="amount")
        petty_cash.void_transaction(store, ACTOR, 3, reason="amount")
        funding.add_expense(
            store,
            ACTOR,
            grant,
            category="staff",
            amount_cents=115000,
            spent_on=BUY,
            description="staff",
        )
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=cash,
            kind="spend",
            amount_cents=570,
            occurred_on=BUY,
            description="pens",
        )
    else:
        funding.correct_expense(store, ACTOR, 1, amount_cents=115000, reason="amount")
        petty_cash.correct_transaction(store, ACTOR, 3, amount_cents=570, reason="amount")
    assert _costs(store, NOV) == _costs(store, "2026-12-10") == (158333, 11905, False)
    assert _costs(store, DEC) == (148333, 12085, False)
    assert _pack_spend(store, grant, "2026-11-02", NOV) == 158333
    assert _pack_spend(store, grant, "2026-12-01", DEC) == -10000
    assert (
        petty_cash.petty_report(store, as_of=DEC, days=11, reconcile_stale_days=14)["totals"][
            "spend_in_window_cents"
        ]
        == -180
    )
    for table, key, old in (
        ("grant_expenses", "spent_on", 1),
        ("petty_transactions", "occurred_on", 3),
    ):
        row = store.conn.execute(
            f"SELECT {key}, posted_on FROM {table} WHERE corrects_id=?", (old,)
        ).fetchone()
        assert tuple(row) == (BUY, DEC)
    with pytest.raises(RuleError, match="grant-expense-correct"):
        funding.add_expense(
            store,
            ACTOR,
            grant,
            category="staff",
            amount_cents=115000,
            spent_on=BUY,
            description="staff",
        )
    with pytest.raises(RuleError, match="petty-transaction-correct"):
        petty_cash.record_transaction(
            store,
            ACTOR,
            float_id=cash,
            kind="spend",
            amount_cents=570,
            occurred_on=BUY,
            description="pens",
        )
    later = "2026-12-12"
    desk_on(later)
    with pytest.raises(RuleError):
        funding.correct_expense(store, ACTOR, 1, amount_cents=750001, reason="over budget")
    with pytest.raises(RuleError):
        petty_cash.correct_transaction(store, ACTOR, 3, amount_cents=13000, reason="overdraw")
    assert _costs(store, later) == (148333, 12085, False)
    funding.correct_expense(store, ACTOR, 1, amount_cents=110000, reason="revised")
    petty_cash.correct_transaction(store, ACTOR, 3, amount_cents=500, reason="revised")
    restored = Store(tmp_path / "restored.db")
    try:
        transfer.import_bundle(restored, ACTOR, transfer.export_bundle(store))
        assert _costs(restored, NOV) == (158333, 11905, False)
        assert _costs(restored, DEC) == (148333, 12085, False)
        assert _costs(restored, later) == (143333, 12155, False)
    finally:
        restored.close()
    funding.correct_expense(store, ACTOR, 1, amount_cents=400000, reason="higher cost")
    assert _costs(store, later)[2]


def test_petty_counts_and_resolutions_only_enter_on_their_day(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    cash = _petty(clinic)

    def count(amount):
        return petty_cash.reconcile_float(
            store,
            ACTOR,
            float_id=cash,
            counted_cents=amount,
            counter_staff_id=clinic["supervisor"]["id"],
        )

    def report(day):
        return petty_cash.petty_report(store, as_of=day, reconcile_stale_days=14)

    count(11905)
    before = report(NOV)
    desk_on(DEC)
    petty_cash.correct_transaction(store, ACTOR, 3, amount_cents=570, reason="amount")
    count(12085)
    assert not report(DEC)["unresolved_variances"]
    rec = count(12000)
    assert rec["variance_cents"] == -85
    assert report(NOV) == before
    assert before["floats"][0]["days_since_reconciled"] == 0
    assert not before["unresolved_variances"]
    desk_on("2026-12-12")
    petty_cash.resolve_variance(store, ACTOR, rec["reconciliation_id"], resolution_note="recount")
    assert report(DEC)["totals"]["unresolved_variances"] == 1
    assert not report("2026-12-12")["unresolved_variances"]


def test_top_up_correction_checks_only_net_amount(clinic, desk_on):
    desk_on(NOV)
    store = clinic["store"]
    _petty(clinic)
    desk_on(DEC)
    # Removing the whole top-up would overdraw. Reducing it by 1.00 is safe.
    petty_cash.correct_transaction(store, ACTOR, 1, amount_cents=14900, reason="recount")
    with pytest.raises(RuleError, match="above its limit"):
        petty_cash.correct_transaction(store, ACTOR, 1, amount_cents=23100, reason="limit")
    report = petty_cash.petty_report(store, as_of=DEC, reconcile_stale_days=14)
    assert report["floats"][0]["balance_cents"] == 11805


def test_programme_totals_only_include_that_days_grants(store, desk_on):
    desk_on(NOV)
    grant = _grant(store)

    def report(day):
        return funding.funding_report(
            store, as_of=day, overspend_margin_percent=14, ending_within_days=14
        )["programmes"][0]

    before = report(NOV)
    desk_on(DEC)
    funding.transition_grant(store, ACTOR, grant, to_status="closed")
    pending = funding.add_grant(
        store,
        ACTOR,
        programme_id=1,
        funder="Second fund",
        currency="EGP",
        amount_cents=50000,
        applied_on=DEC,
    )
    assert report(NOV) == before
    desk_on("2026-12-12")
    funding.transition_grant(store, ACTOR, pending["id"], to_status="awarded")
    assert report(NOV) == before
    assert report(DEC)["grants_by_status"] == {"closed": 1, "applied": 1}
    assert report(DEC)["awarded_by_currency"] == {"USD": 1200000, "EGP": 0}
    assert report("2026-12-12")["awarded_by_currency"]["EGP"] == 50000
