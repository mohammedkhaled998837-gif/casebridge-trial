"""Procurement report as of a past day keeps that month's money.

Hand calculation: order 100000 approved 2026-03-02. Invoice 10000
received 2026-03-10, due 2026-03-20, approved 2026-03-12, paid
2026-04-10. A second invoice 5000 is received 2026-05-05.

March report (2026-03-31): paid 0, unpaid 10000, overdue 1,
committed 100000, no spend yet. April report (2026-04-30): paid
10000, unpaid 0, committed 90000, spend interpreters 10000; the May
invoice is not in April at all.
"""

from casebridge import procurement, procurement_orders
from tests.conftest import ACTOR


def test_april_payment_does_not_rewrite_march_procurement_report(clinic):
    store = clinic["store"]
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
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2026-03-02"
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-1",
        amount_cents=10_000,
        received_on="2026-03-10",
        due_on="2026-03-20",
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
        on="2026-03-12",
    )
    procurement_orders.transition_invoice(
        store, ACTOR, invoice["id"], to_status="paid", on="2026-04-10"
    )
    procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-2",
        amount_cents=5_000,
        received_on="2026-05-05",
        due_on="2026-05-20",
    )

    march = procurement_orders.procurement_report(store, as_of="2026-03-31")
    assert march["totals"]["paid_cents"] == 0
    assert march["totals"]["unpaid_cents"] == 10_000
    assert march["totals"]["overdue_invoices"] == 1
    assert march["totals"]["committed_unpaid_cents"] == 100_000
    assert march["spend_by_category_cents"] == {}

    april = procurement_orders.procurement_report(store, as_of="2026-04-30")
    assert april["totals"]["paid_cents"] == 10_000
    assert april["totals"]["unpaid_cents"] == 0
    assert april["totals"]["unpaid_invoices"] == 0
    assert april["totals"]["committed_unpaid_cents"] == 90_000
    assert april["spend_by_category_cents"] == {"interpreters": 10_000}
