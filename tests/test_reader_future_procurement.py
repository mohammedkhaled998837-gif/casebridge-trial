"""Reader: procurement movements that happened cannot be dated tomorrow.

Hand calculation: order 1000.00 (100000 cents), invoice 600.00
(60000 cents). Future-dated approval, invoice receipt, order receipt
and invoice payment are refused by field name and record nothing, so
invoiced/paid stay 0 until the same steps happen today; then invoiced
60000, paid 60000, remaining 40000. A future due_on stays legal.
"""

from datetime import date, timedelta

import pytest

from casebridge import procurement, procurement_orders
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_procurement_movements_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    supplier = procurement.add_supplier(
        store, ACTOR, name="City Interpreters Ltd", category="interpreters"
    )
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="March interpreting",
        amount_cents=100_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="interpreters",
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement_orders.approve_order(
            store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on=future
        )
    assert procurement_orders.list_orders(store)[0]["status"] == "draft"
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement_orders.transition_order(
            store, ACTOR, order["id"], to_status="received", on=future
        )
    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        procurement_orders.add_invoice(
            store,
            ACTOR,
            purchase_order_id=order["id"],
            invoice_ref="INV-1",
            amount_cents=60_000,
            received_on=future,
        )
    detail = procurement_orders.list_orders(store)[0]
    assert detail["status"] == "approved"
    assert detail["invoiced_cents"] == 0
    assert detail["paid_cents"] == 0
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=60_000,
        due_on=future,
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        procurement_orders.transition_invoice(
            store, ACTOR, invoice["id"], to_status="paid", on=future
        )
    detail = procurement_orders.list_orders(store)[0]
    assert detail["invoiced_cents"] == 60_000
    assert detail["paid_cents"] == 0
    paid = procurement_orders.transition_invoice(store, ACTOR, invoice["id"], to_status="paid")
    assert paid["paid_on"] == date.today().isoformat()
    detail = procurement_orders.list_orders(store)[0]
    assert detail["paid_cents"] == 60_000
    assert detail["remaining_cents"] == 40_000
