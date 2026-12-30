"""Money case 11: a closed month never changes.

Hand numbers, in cents. A supplier invoice of 16000 (160.00) is
received and approved in December 2025, so December (also the
quarter and year end) reads unpaid 16000, disputed 0. In January
it is disputed (cancelled) and reissued for 16000: December still
reads unpaid 16000 and disputed 0, January reads unpaid 16000
(the reissue) and disputed 1 (the cancelled original, in its own
month). The reissue is then paid with its true day 2026-01-20,
recorded after the correction: January reads paid 16000 and
December still reads unpaid 16000.

Separately, a disbursement of 16000 paid in January has 4100
(41.00) recovered in February: January still reads recovered 0
and outstanding 16000, February reads recovered 4100 and
outstanding 11900, and the matter list as of January agrees.
"""

import pytest

from casebridge import disbursements, procurement, procurement_orders
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, CHOICES, make_matter


def test_money11_closed_month_never_changes(clinic):
    store = clinic["store"]
    supplier = procurement.add_supplier(
        store, ACTOR, name="City Interpreters Ltd", category="interpreters"
    )
    order = procurement_orders.add_order(
        store,
        ACTOR,
        supplier_id=supplier["id"],
        title="December interpreting",
        amount_cents=50_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="interpreters",
    )
    procurement_orders.approve_order(
        store, ACTOR, order["id"], approved_by_staff_id=clinic["supervisor"]["id"], on="2025-12-01"
    )
    invoice = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-160",
        amount_cents=16_000,
        received_on="2025-12-10",
        due_on="2026-01-09",
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
        on="2025-12-12",
    )
    december = procurement_orders.procurement_report(store, as_of="2025-12-31")["totals"]
    assert december["unpaid_cents"] == 16_000
    assert december["disputed_invoices"] == 0

    # January: cancel (dispute) and reissue the same 160.00.
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        invoice["id"],
        to_status="disputed",
        on="2026-01-15",
        dispute_note="cancelled and reissued",
    )
    reissue = procurement_orders.add_invoice(
        store,
        ACTOR,
        purchase_order_id=order["id"],
        invoice_ref="INV-160R",
        amount_cents=16_000,
        received_on="2026-01-16",
        due_on="2026-02-15",
    )
    procurement_orders.transition_invoice(
        store,
        ACTOR,
        reissue["id"],
        to_status="approved",
        approved_by_staff_id=clinic["supervisor"]["id"],
        on="2026-01-17",
    )

    # December, the quarter end and the year end are the same day.
    december = procurement_orders.procurement_report(store, as_of="2025-12-31")["totals"]
    assert december["unpaid_cents"] == 16_000
    assert december["disputed_invoices"] == 0
    january = procurement_orders.procurement_report(store, as_of="2026-01-31")["totals"]
    assert january["unpaid_cents"] == 16_000
    assert january["disputed_invoices"] == 1

    # A payment that truly happened on 2026-01-20, recorded after
    # the correction, is accepted with its true day.
    procurement_orders.transition_invoice(
        store, ACTOR, reissue["id"], to_status="paid", on="2026-01-20"
    )
    january = procurement_orders.procurement_report(store, as_of="2026-01-31")["totals"]
    assert january["paid_cents"] == 16_000
    december = procurement_orders.procurement_report(store, as_of="2025-12-31")["totals"]
    assert december["unpaid_cents"] == 16_000
    assert december["paid_cents"] == 0

    # But a transition dated before the invoice existed is refused
    # by name and records nothing.
    with pytest.raises(ValidationError, match="received_on"):
        procurement_orders.transition_invoice(
            store, ACTOR, invoice["id"], to_status="received", on="2025-12-01"
        )

    # February recovery of 41.00 on a January disbursement.
    _, _, matter = make_matter(clinic)
    item = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        description="Court fee",
        amount_cents=16_000,
        requested_by_staff_id=clinic["attorney"]["id"],
        category="court_fee",
        incurred_on="2026-01-10",
    )
    disbursements.decide_disbursement(
        store,
        ACTOR,
        item["id"],
        decision="approved",
        decided_by_staff_id=clinic["supervisor"]["id"],
        choices=CHOICES,
        on="2026-01-11",
    )
    disbursements.pay_disbursement(store, ACTOR, item["id"], on="2026-01-12")
    disbursements.record_recovery(store, ACTOR, item["id"], amount_cents=4_100, on="2026-02-10")
    january_totals = disbursements.disbursements_report(store, as_of="2026-01-31")["totals"]
    assert january_totals["recovered_cents"] == 0
    assert january_totals["outstanding_cents"] == 16_000
    february_totals = disbursements.disbursements_report(store, as_of="2026-02-28")["totals"]
    assert february_totals["recovered_cents"] == 4_100
    assert february_totals["outstanding_cents"] == 11_900
    january_rows = disbursements.list_disbursements(
        store, matter_id=matter["id"], as_of="2026-01-31"
    )
    assert january_rows[0]["outstanding_cents"] == 16_000
