"""Money case 13: quantity correction after the invoice was paid.

Hand calculation: order 50000 cents = 100 units at 500. Invoice
INV-1 50000 received 2026-11-10, approved 2026-11-12, paid
2026-11-20, so November paid is 50000. The quantity was really
80 units = 40000, difference -10000: credit note CN-1 -10000
received 2026-12-15, approved 2026-12-16, paid 2026-12-17.
November stays 50000 and December net paid is 40000. A second
correction to 70 units = 35000 adds only the new -10000 in
January: December stays 40000, January net paid is 30000.
Credits beyond the 50000 actually paid are refused by name, as
are a credit with no variance note, one dated before the
payment, and disputing the paid invoice itself (the refusal
names invoice-add as the command that resolves it).
"""

import pytest

from casebridge import procurement, procurement_orders
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _paid_order(clinic):
    store = clinic["store"]
    supplier = procurement.add_supplier(
        store, ACTOR, name="City Interpreters Ltd", category="interpreters"
    )
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="100 units interpreting",
        amount_cents=50_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="interpreters",
    )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-11-03"
    )
    procurement_orders.transition_order(
        store, ACTOR, order["id"], to_status="received", on="2026-11-09"
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=50_000,
        received_on="2026-11-10",
        due_on="2026-11-30",
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
        on="2026-11-12",
    )
    procurement_orders.transition_invoice(
        store, ACTOR, invoice["id"], to_status="paid", on="2026-11-20"
    )
    return order, invoice


def _credit(clinic, order, ref, amount, received, approved, paid):
    store = clinic["store"]
    note = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref=ref,
        amount_cents=amount,
        received_on=received,
        due_on=received,
        variance_note="quantity correction at the work-day price",
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        note["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
        on=approved,
    )
    return procurement_orders.transition_invoice(
        store, ACTOR, note["id"], to_status="paid", on=paid
    )


def test_credit_note_corrects_paid_quantity_difference_only(clinic):
    store = clinic["store"]
    order, invoice = _paid_order(clinic)
    november = procurement_orders.procurement_report(store, as_of="2026-11-30")
    assert november["totals"]["paid_cents"] == 50_000

    with pytest.raises(StateError, match="invoice-add"):
        procurement_orders.transition_invoice(
            store,
            ACTOR,
            invoice["id"],
            to_status="disputed",
            on="2026-12-15",
            dispute_note="quantity 80 not 100",
        )
    with pytest.raises(RuleError, match="variance_note"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="CN-0",
            amount_cents=-10_000,
            received_on="2026-12-15",
            due_on="2026-12-15",
        )
    with pytest.raises(RuleError, match="before the payment"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="CN-0",
            amount_cents=-10_000,
            received_on="2026-11-19",
            due_on="2026-11-19",
            variance_note="quantity 80 not 100",
        )
    with pytest.raises(RuleError, match="exceeds the 50000"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="CN-0",
            amount_cents=-60_000,
            received_on="2026-12-15",
            due_on="2026-12-15",
            variance_note="quantity 80 not 100",
        )
    with pytest.raises(ValidationError, match="must not be zero"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="CN-0",
            amount_cents=0,
            received_on="2026-12-15",
            due_on="2026-12-15",
        )

    _credit(clinic, order, "CN-1", -10_000, "2026-12-15", "2026-12-16", "2026-12-17")
    november = procurement_orders.procurement_report(store, as_of="2026-11-30")
    december = procurement_orders.procurement_report(store, as_of="2026-12-31")
    assert november["totals"]["paid_cents"] == 50_000
    assert december["totals"]["paid_cents"] == 40_000
    assert december["spend_by_category_cents"] == {"interpreters": 40_000}

    _credit(clinic, order, "CN-2", -10_000, "2027-01-15", "2027-01-16", "2027-01-17")
    december = procurement_orders.procurement_report(store, as_of="2026-12-31")
    january = procurement_orders.procurement_report(store, as_of="2027-01-31")
    assert december["totals"]["paid_cents"] == 40_000
    assert january["totals"]["paid_cents"] == 30_000

    with pytest.raises(RuleError, match="exceeds the 30000"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="CN-3",
            amount_cents=-40_000,
            received_on="2027-02-01",
            due_on="2027-02-01",
            variance_note="quantity correction at the work-day price",
        )
