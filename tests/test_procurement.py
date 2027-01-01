"""Procurement: contracts notice, segregation, invoice matching, report."""

from datetime import date

import pytest

from casebridge import procurement, procurement_orders
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _supplier(clinic, **kw):
    kw.setdefault("name", "City Interpreters Ltd")
    kw.setdefault("category", "interpreters")
    return procurement.add_supplier(clinic["store"], ACTOR, **kw)


def _order(clinic, supplier_id, **kw):
    kw.setdefault("title", "March interpreting")
    kw.setdefault("amount_cents", 100_000)
    kw.setdefault("requested_by_staff_id", clinic["attorney"]["id"])
    kw.setdefault("category", "interpreters")
    return procurement_orders.add_order(clinic["store"], ACTOR, supplier_id=supplier_id, **kw)


def test_supplier_unique_and_end_blocked_by_open_order(clinic):
    supplier = _supplier(clinic)
    with pytest.raises(RuleError):
        _supplier(clinic, name="city  interpreters ltd")
    order = _order(clinic, supplier["id"])
    with pytest.raises(RuleError):
        procurement.transition_supplier(clinic["store"], ACTOR, supplier["id"], to_status="ended")
    procurement_orders.transition_order(clinic["store"], ACTOR, order["id"], to_status="cancelled")
    ended = procurement.transition_supplier(
        clinic["store"], ACTOR, supplier["id"], to_status="ended"
    )
    assert ended["status"] == "ended"
    with pytest.raises(StateError):
        procurement.transition_supplier(clinic["store"], ACTOR, supplier["id"], to_status="active")


def test_contract_notice_deadline_and_late_notice(clinic):
    supplier = _supplier(clinic)
    store = clinic["store"]
    contract = procurement.add_contract(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Interpreting framework",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        notice_days=90,
        annual_value_cents=1_200_000,
        auto_renew=True,
        owner_staff_id=clinic["supervisor"]["id"],
    )
    assert contract["notice_deadline_on"] == "2026-10-02"
    procurement.transition_contract(
        store, ACTOR, contract["id"], to_status="active", on="2026-01-01"
    )
    report = procurement_orders.procurement_report(store, as_of="2026-10-10")
    assert report["totals"]["notice_overdue"] == 1
    with pytest.raises(ValidationError):  # late notice needs agreement note
        procurement.transition_contract(
            store, ACTOR, contract["id"], to_status="notice_given", on="2026-10-10"
        )
    noticed = procurement.transition_contract(
        store,
        ACTOR,
        contract["id"],
        to_status="notice_given",
        on="2026-10-10",
        note="Supplier agreed late notice by email",
    )
    assert noticed["status"] == "notice_given"
    assert noticed["notice_given_on"] == "2026-10-10"


def test_order_segregation_and_invoice_matching(clinic):
    supplier = _supplier(clinic)
    store = clinic["store"]
    order = _order(clinic, supplier["id"])
    with pytest.raises(StateError):  # invoice before approval
        procurement_orders.add_invoice(
            store, ACTOR, purchase_order_id=order["id"], invoice_ref="INV-1", amount_cents=10_000
        )
    with pytest.raises(RuleError):  # requester cannot approve
        procurement_orders.approve_order(
            store, ACTOR, order["id"], approved_by_staff_id=clinic["attorney"]["id"]
        )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-03-01"
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=60_000,
        received_on="2026-03-10",
        due_on="2026-04-09",
    )
    with pytest.raises(RuleError):  # duplicate ref for supplier
        procurement_orders.add_invoice(
            store, ACTOR, purchase_order_id=order["id"], invoice_ref="INV-1", amount_cents=1_000
        )
    with pytest.raises(RuleError):  # cumulative exceeds order, no variance note
        procurement_orders.add_invoice(
            store, ACTOR, purchase_order_id=order["id"], invoice_ref="INV-2", amount_cents=50_000
        )
    second = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-2",
        amount_cents=50_000,
        received_on="2026-03-12",
        due_on="2026-04-11",
        variance_note="Extra session authorised by supervisor",
    )
    assert second["status"] == "received"
    detail = procurement_orders.list_orders(store)[0]
    assert detail["invoiced_cents"] == 110_000
    assert detail["remaining_cents"] == -10_000
    with pytest.raises(RuleError):  # requester cannot approve invoice
        procurement_orders.transition_invoice(
            store,
            ACTOR,
            invoice["id"],
            to_status="approved",
            approved_by_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(StateError):  # cannot pay before approval
        procurement_orders.transition_invoice(store, ACTOR, invoice["id"], to_status="paid")
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
    )
    paid = procurement_orders.transition_invoice(
        store, ACTOR, invoice["id"], to_status="paid", on="2026-04-01"
    )
    assert paid["paid_on"] == "2026-04-01"


def test_invoice_dispute_and_report(clinic):
    supplier = _supplier(clinic)
    store = clinic["store"]
    order = _order(clinic, supplier["id"], amount_cents=20_000)
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-03-01"
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-9",
        amount_cents=20_000,
        received_on="2026-03-05",
        due_on="2026-03-20",
    )
    report = procurement_orders.procurement_report(store, as_of="2026-03-25")
    assert report["totals"]["overdue_invoices"] == 1
    assert report["totals"]["unpaid_cents"] == 20_000
    assert report["totals"]["committed_unpaid_cents"] == 20_000
    with pytest.raises(ValidationError):
        procurement_orders.transition_invoice(store, ACTOR, invoice["id"], to_status="disputed")
    disputed = procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="disputed",
        dispute_note="Charged for a cancelled session",
    )
    assert disputed["status"] == "disputed"
    back = procurement_orders.transition_invoice(store, ACTOR, invoice["id"], to_status="received")
    assert back["status"] == "received"
    listed = procurement.list_suppliers(store, status="active")
    assert listed[0]["open_purchase_orders"] == 1


def test_a_contract_counts_from_its_first_day(clinic):
    store = clinic["store"]
    supplier = procurement.add_supplier(store, ACTOR, name="City Interpreters Ltd")
    for start, end, value in (
        ("2026-01-01", "2026-12-31", 1_200_000),
        ("2027-01-01", "2027-12-31", 1_300_000),
    ):
        contract = procurement.add_contract(
            store,
            ACTOR,
            supplier_id=supplier["id"],
            title=f"Interpreting from {start}",
            starts_on=start,
            ends_on=end,
            annual_value_cents=value,
        )
        procurement.transition_contract(
            store, ACTOR, contract["id"], to_status="active", on="2026-01-02"
        )
    for day, value in ((date(2026, 12, 10), 1_200_000), (date(2027, 1, 2), 1_300_000)):
        rows = procurement.contracts_report_rows(store, day)
        assert (len(rows["active_contracts"]), rows["annual_value_cents"]) == (1, value)
    rolling = procurement.add_contract(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="Water",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        annual_value_cents=50_000,
        auto_renew=True,
    )
    procurement.transition_contract(
        store, ACTOR, rolling["id"], to_status="active", on="2026-01-02"
    )
    rows = procurement.contracts_report_rows(store, date(2027, 1, 2))
    assert rows["annual_value_cents"] == 1_350_000
