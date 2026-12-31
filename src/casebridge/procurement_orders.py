"""Purchase orders and supplier invoices with segregation of duties.

Operations only, money in integer cents. The person who requests a
purchase order never approves it; invoices are matched against the
order, and cumulative invoicing beyond the order value needs a
variance note. An invoice is approved by someone other than the
requester before it can be paid.
"""

from datetime import date

from . import helpers, listing, procurement, validation
from .entries import Conn, Counts, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

PO_STATUSES = ("draft", "approved", "received", "cancelled")
INVOICE_STATUSES = ("received", "approved", "paid", "disputed")


def order_detail(conn: Conn, order_id: int) -> Record:
    order = helpers.fetch_dict(conn, "purchase_orders", order_id)
    invoices = helpers.select_rows(
        conn, "supplier_invoices WHERE purchase_order_id = ? ORDER BY received_on, id", (order_id,)
    )
    order["invoices"] = invoices
    order["invoiced_cents"] = sum(
        int(i["amount_cents"]) for i in invoices if i["status"] != "disputed"
    )
    order["paid_cents"] = sum(int(i["amount_cents"]) for i in invoices if i["status"] == "paid")
    order["remaining_cents"] = int(order["amount_cents"]) - int(order["invoiced_cents"])
    return order


def add_order(
    store: Store,
    actor: str,
    *,
    supplier_id: int,
    title: str,
    amount_cents: int,
    requested_by_staff_id: int,
    category: str = "other",
    contract_id: int | None = None,
    note: str = "",
) -> Record:
    actor, title = helpers.actor_text(actor, title, "title")
    amount_cents, category = helpers.int_choice(
        amount_cents,
        "amount_cents",
        1,
        10**12,
        category,
        "category",
        procurement.SUPPLIER_CATEGORIES,
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        supplier = helpers.get_row(conn, "suppliers", supplier_id)
        if supplier["status"] != "active":
            raise RuleError(f"supplier {supplier_id} is {supplier['status']}; orders need active")
        requester = helpers.get_row(conn, "staff", requested_by_staff_id)
        if not requester["active"]:
            raise RuleError(f"staff {requested_by_staff_id} is inactive")
        if contract_id is not None:
            contract = helpers.get_row(conn, "supplier_contracts", contract_id)
            if int(contract["supplier_id"]) != supplier_id:
                raise RuleError("contract belongs to a different supplier")
            if contract["status"] not in ("active", "notice_given"):
                raise RuleError(f"contract {contract_id} is {contract['status']}")
        order_id = helpers.insert_fields(
            conn,
            "purchase_orders",
            "supplier_id contract_id title category amount_cents requested_by_staff_id note",
            (supplier_id, contract_id, title, category, amount_cents, requested_by_staff_id, note),
        )
        helpers.audit(
            conn,
            actor,
            "purchase_order.add",
            "purchase_orders",
            order_id,
            f"supplier={supplier_id} amount_cents={amount_cents}",
        )
        return order_detail(conn, order_id)


def approve_order(
    store: Store, actor: str, order_id: int, *, approved_by_staff_id: int, on: object = None
) -> Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        order = helpers.fetch_status(conn, "purchase_orders", order_id, "draft", "purchase order")
        approver = helpers.get_row(conn, "staff", approved_by_staff_id)
        if not approver["active"]:
            raise RuleError(f"staff {approved_by_staff_id} is inactive")
        if approved_by_staff_id == int(order["requested_by_staff_id"]):
            raise RuleError("requester cannot approve their own purchase order")
        helpers.update_fields(
            conn,
            "purchase_orders",
            order_id,
            "status approved_by_staff_id ordered_on",
            ("approved", approved_by_staff_id, day.isoformat()),
        )
        helpers.audit(
            conn,
            actor,
            "purchase_order.approve",
            "purchase_orders",
            order_id,
            f"approver={approved_by_staff_id}",
        )
        return order_detail(conn, order_id)


def transition_order(
    store: Store, actor: str, order_id: int, *, to_status: str, on: object = None
) -> Record:
    """Mark received, or cancel while no live invoices exist."""
    actor, to_status = helpers.actor_choice(actor, to_status, "status", ("received", "cancelled"))
    day = validation.parse_date(on, "on") if on is not None else date.today()
    validation.require_not_future(day, "on")
    with store.write() as conn:
        order = helpers.get_row(conn, "purchase_orders", order_id)
        if to_status == "received":
            if order["status"] != "approved":
                raise StateError(f"purchase order {order_id} is {order['status']}")
            helpers.update_fields(
                conn,
                "purchase_orders",
                order_id,
                "status received_on",
                ("received", day.isoformat()),
            )
        else:
            if order["status"] not in ("draft", "approved"):
                raise StateError(f"purchase order {order_id} is {order['status']}")
            live = helpers.row_count(
                conn,
                "supplier_invoices WHERE purchase_order_id = ? AND status != 'disputed'",
                (order_id,),
            )
            if live:
                raise RuleError("purchase order has live invoices; cannot cancel")
            helpers.update_fields(
                conn,
                "purchase_orders",
                order_id,
                "status cancelled_on",
                ("cancelled", day.isoformat()),
            )
        helpers.audit(
            conn, actor, "purchase_order.transition", "purchase_orders", order_id, to_status
        )
        return order_detail(conn, order_id)


list_orders = listing.detail_lister(
    "purchase_orders|id|supplier_id:int? status:str?",
    order_detail,
    (
        ("parent", "supplier_id", "supplier_id", "suppliers"),
        ("choice", "status", "status", PO_STATUSES),
    ),
)


def _present_invoice_as_of(invoice: Record, day: date) -> None:
    """Show the invoice as it stood on ``day`` (money case 11).

    A closed month never changes: a dispute recorded in January
    must not rewrite December's report, so each transition counts
    from its own recorded day. Rows from before those days were
    recorded keep NULL and present with their stored status; the
    day is not invented.
    """

    def _day(field: str) -> date | None:
        value = invoice.get(field)
        return date.fromisoformat(str(value)) if value else None

    approved_on = _day("approved_on")
    disputed_on = _day("disputed_on")
    returned_on = _day("dispute_returned_on")
    paid_on = _day("paid_on")
    if disputed_on and disputed_on <= day and (returned_on is None or day < returned_on):
        invoice["status"] = "disputed"
        invoice["paid_on"] = None
    elif invoice["status"] == "disputed" and disputed_on and day < disputed_on:
        invoice["status"] = "approved" if approved_on and approved_on <= day else "received"
        invoice["dispute_note"] = ""
    elif invoice["status"] == "paid" and paid_on and paid_on > day:
        # Paid after the report day: on that day it was still approved
        # and unpaid, and the payment belongs to its own month.
        invoice["status"] = "approved"
        invoice["paid_on"] = None
    if approved_on and approved_on > day and invoice["status"] == "approved":
        invoice["status"] = "received"
        invoice["approved_by_staff_id"] = None
        invoice["approved_on"] = None
    if disputed_on and disputed_on > day:
        invoice["disputed_on"] = None
        invoice["dispute_returned_on"] = None


def invoice_detail(conn: Conn, invoice_id: int, *, as_of: date | None = None) -> Record:
    invoice = helpers.fetch_dict(conn, "supplier_invoices", invoice_id)
    day = as_of or date.today()
    _present_invoice_as_of(invoice, day)
    invoice["overdue"] = bool(
        invoice["status"] in ("received", "approved")
        and date.fromisoformat(str(invoice["due_on"])) < day
    )
    return invoice


def _credit_headroom_cents(conn: Conn, order_id: int, *, exclude_id: int | None = None) -> int:
    """Paid money a credit note may still correct on this order.

    Positive paid invoices are what the supplier actually received;
    credit notes already recorded (not disputed) have used part of
    that, so a second correction may only add its new difference.
    """
    rows = helpers.select_rows(conn, "supplier_invoices WHERE purchase_order_id = ?", (order_id,))
    paid_positive = sum(
        int(i["amount_cents"]) for i in rows if i["status"] == "paid" and int(i["amount_cents"]) > 0
    )
    credits = -sum(
        int(i["amount_cents"])
        for i in rows
        if int(i["amount_cents"]) < 0 and i["status"] != "disputed" and int(i["id"]) != exclude_id
    )
    return paid_positive - credits


def add_invoice(
    store: Store,
    actor: str,
    *,
    purchase_order_id: int,
    invoice_ref: str,
    amount_cents: int,
    received_on: object = None,
    due_on: object = None,
    variance_note: str = "",
) -> Record:
    """Record an invoice, or a credit note correcting a paid one.

    A negative amount is a credit note (money case 13): the
    quantity turned out smaller after the invoice was paid, so
    only the difference is recorded, dated the correction day,
    with a variance note saying what changed. The paid invoice
    and its month stay unchanged; approving and paying the
    credit note puts the dated difference line at the supplier.
    Cumulative credits may not exceed what was actually paid, so
    a second correction adds only the new difference.
    """
    actor, invoice_ref = helpers.actor_text(actor, invoice_ref, "invoice_ref", 120)
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=-(10**12), maximum=10**12
    )
    if amount_cents == 0:
        raise ValidationError("amount_cents must not be zero")
    received = (
        validation.parse_date(received_on, "received_on")
        if received_on is not None
        else date.today()
    )
    validation.require_not_future(received, "received_on")
    due = validation.parse_date(due_on, "due_on") if due_on is not None else received
    if due < received:
        raise ValidationError("due_on must not be before received_on")
    variance_note = validation.optional_text(variance_note, "variance_note")
    with store.write() as conn:
        order = helpers.get_row(conn, "purchase_orders", purchase_order_id)
        if order["status"] not in ("approved", "received"):
            raise StateError(
                f"purchase order {purchase_order_id} is {order['status']};"
                " invoices need an approved order"
            )
        duplicate = conn.execute(
            "SELECT i.id FROM supplier_invoices i"
            " JOIN purchase_orders p ON p.id = i.purchase_order_id"
            " WHERE p.supplier_id = ? AND i.invoice_ref = ?",
            (int(order["supplier_id"]), invoice_ref),
        ).fetchone()
        if duplicate is not None:
            raise RuleError(f"invoice reference {invoice_ref!r} already recorded for this supplier")
        detail = order_detail(conn, purchase_order_id)
        if amount_cents < 0:
            blockers = []
            if not variance_note:
                blockers.append("a variance_note explaining the quantity correction is required")
            paid_days = [
                date.fromisoformat(str(i["paid_on"]))
                for i in detail["invoices"]
                if i["status"] == "paid" and int(i["amount_cents"]) > 0 and i.get("paid_on")
            ]
            if not paid_days:
                blockers.append(
                    "no paid invoice on this order to correct; dispute the unpaid invoice instead"
                )
            elif received < max(paid_days):
                blockers.append(
                    f"received_on {received.isoformat()} is before the payment"
                    f" on {max(paid_days).isoformat()};"
                    " date the credit note the correction day"
                )
            headroom = _credit_headroom_cents(conn, purchase_order_id)
            if -amount_cents > headroom:
                blockers.append(
                    f"credit {-amount_cents} exceeds the {headroom} cents"
                    " still paid on this order after earlier corrections"
                )
            if blockers:
                raise RuleError("credit note refused: " + "; ".join(blockers))
        elif (
            int(detail["invoiced_cents"]) + amount_cents > int(order["amount_cents"])
            and not variance_note
        ):
            raise RuleError(
                "cumulative invoicing exceeds the purchase order value;"
                " a variance_note explaining the excess is required"
            )
        invoice_id = helpers.insert_fields(
            conn,
            "supplier_invoices",
            "purchase_order_id invoice_ref amount_cents received_on due_on variance_note",
            (
                purchase_order_id,
                invoice_ref,
                amount_cents,
                received.isoformat(),
                due.isoformat(),
                variance_note,
            ),
        )
        helpers.audit(
            conn,
            actor,
            "invoice.add",
            "supplier_invoices",
            invoice_id,
            f"order={purchase_order_id} amount_cents={amount_cents}",
        )
        return invoice_detail(conn, invoice_id, as_of=received)


def transition_invoice(
    store: Store,
    actor: str,
    invoice_id: int,
    *,
    to_status: str,
    approved_by_staff_id: int | None = None,
    on: object = None,
    dispute_note: str = "",
) -> Record:
    """Approve (not the requester), pay, dispute, or return from dispute."""
    actor, to_status, day, dispute_note = helpers.transition_inputs(
        actor, to_status, INVOICE_STATUSES, on, dispute_note, "status/on/dispute_note"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        invoice = helpers.get_row(conn, "supplier_invoices", invoice_id)
        current = str(invoice["status"])
        allowed = {
            "received": ("approved", "disputed"),
            "approved": ("paid", "disputed"),
            "disputed": ("received",),
            "paid": (),
        }[current]
        if to_status not in allowed:
            if current == "paid":
                raise StateError(
                    f"invoice {invoice_id} is paid; cannot move to {to_status};"
                    " the paid invoice and its month stay unchanged;"
                    " record a quantity correction as a dated credit note with"
                    " invoice-add --amount-cents -<difference>"
                    " --received-on <correction day>"
                    " --variance-note '<what changed>',"
                    " then approve and pay the credit note"
                )
            raise StateError(f"invoice {invoice_id} is {current}; cannot move to {to_status}")
        if current == "disputed" and to_status == "received" and int(invoice["amount_cents"]) < 0:
            headroom = _credit_headroom_cents(
                conn, int(invoice["purchase_order_id"]), exclude_id=invoice_id
            )
            if -int(invoice["amount_cents"]) > headroom:
                raise RuleError(
                    f"credit note {-int(invoice['amount_cents'])} exceeds the"
                    f" {headroom} cents still paid on this order"
                    " after earlier corrections; it stays disputed"
                )
        received_on = date.fromisoformat(str(invoice["received_on"]))
        if day < received_on:
            raise ValidationError(
                f"on {day.isoformat()} is before the invoice received_on {received_on.isoformat()}"
            )
        if to_status == "approved":
            if approved_by_staff_id is None:
                raise ValidationError("approved_by_staff_id is required to approve an invoice")
            approver = helpers.get_row(conn, "staff", approved_by_staff_id)
            if not approver["active"]:
                raise RuleError(f"staff {approved_by_staff_id} is inactive")
            order = helpers.get_row(conn, "purchase_orders", int(invoice["purchase_order_id"]))
            if approved_by_staff_id == int(order["requested_by_staff_id"]):
                raise RuleError("purchase order requester cannot approve its invoice")
        if to_status == "disputed" and not dispute_note:
            raise ValidationError("dispute_note is required when disputing an invoice")
        helpers.update_fields(
            conn,
            "supplier_invoices",
            invoice_id,
            status=to_status,
            approved_by_staff_id=helpers.keep_unless(approved_by_staff_id, to_status, "approved"),
            approved_on=helpers.keep_unless(day.isoformat(), to_status, "approved"),
            paid_on=helpers.keep_unless(day.isoformat(), to_status, "paid"),
            disputed_on=helpers.keep_unless(day.isoformat(), to_status, "disputed"),
            dispute_returned_on=(
                day.isoformat()
                if current == "disputed" and to_status == "received"
                else None
                if to_status == "disputed"
                else helpers.keep_none(None)
            ),
            dispute_note=helpers.keep_empty(dispute_note),
        )
        helpers.audit(conn, actor, "invoice.transition", "supplier_invoices", invoice_id, to_status)
        return invoice_detail(conn, invoice_id, as_of=day)


def list_invoices(store: Store, *, status: str | None = None, as_of: object = None) -> list[Record]:
    """Invoices received by the as-of day, in that day's status.

    The status filter matches the status the invoice had on the
    day, so an invoice disputed in January still lists as
    approved in December; an invoice received after the day is
    not in the list at all (money case 11).
    """
    if status is not None:
        status = validation.require_choice(status, "status", INVOICE_STATUSES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = store.conn.execute(
        "SELECT id FROM supplier_invoices WHERE received_on <= ? ORDER BY due_on, id",
        (day.isoformat(),),
    ).fetchall()
    invoices = [invoice_detail(store.conn, int(row[0]), as_of=day) for row in rows]
    if status is not None:
        invoices = [i for i in invoices if i["status"] == status]
    return invoices


def _procurement_report_body(store: Store, day: date) -> Record:
    contracts = procurement.contracts_report_rows(store, day)
    orders = list_orders(store)
    invoices = [
        i
        for i in list_invoices(store, as_of=day)
        if date.fromisoformat(str(i["received_on"])) <= day
    ]
    unpaid = [i for i in invoices if i["status"] in ("received", "approved")]
    overdue = [i for i in unpaid if i["overdue"]]
    paid_by_order: dict[int, int] = {}
    for invoice in invoices:
        if invoice["status"] == "paid":
            order_id = int(invoice["purchase_order_id"])
            paid_by_order[order_id] = paid_by_order.get(order_id, 0) + int(invoice["amount_cents"])
    committed = sum(
        int(o["amount_cents"]) - paid_by_order.get(int(o["id"]), 0)
        for o in orders
        if (
            o["status"] in ("approved", "received")
            or (
                o["status"] == "cancelled"
                and o.get("cancelled_on")
                and date.fromisoformat(str(o["cancelled_on"])) > day
            )
        )
        and (not o.get("ordered_on") or date.fromisoformat(str(o["ordered_on"])) <= day)
    )
    spend_by_category: Counts = {}
    order_category = {int(o["id"]): str(o["category"]) for o in orders}
    for invoice in invoices:
        if invoice["status"] == "paid":
            category = order_category[int(invoice["purchase_order_id"])]
            spend_by_category[category] = spend_by_category.get(category, 0) + int(
                invoice["amount_cents"]
            )
    return {
        "as_of": day.isoformat(),
        "totals": {
            "active_suppliers": len(procurement.list_suppliers(store, status="active")),
            "active_contracts": len(contracts["active_contracts"]),
            "contracts_annual_value_cents": contracts["annual_value_cents"],
            "notice_overdue": len(contracts["notice_overdue"]),
            "orders_awaiting_approval": sum(1 for o in orders if o["status"] == "draft"),
            "committed_unpaid_cents": committed,
            "unpaid_invoices": len(unpaid),
            "unpaid_cents": sum(int(i["amount_cents"]) for i in unpaid),
            "overdue_invoices": len(overdue),
            "disputed_invoices": sum(1 for i in invoices if i["status"] == "disputed"),
            "paid_cents": sum(int(i["amount_cents"]) for i in invoices if i["status"] == "paid"),
        },
        "notice_overdue": contracts["notice_overdue"],
        "notice_due_soon": contracts["notice_due_soon"],
        "contracts_ending_90d": contracts["ending_90d"],
        "overdue_invoices": overdue,
        "unpaid_invoices": unpaid,
        "spend_by_category_cents": spend_by_category,
    }


procurement_report = listing.report_maker(_procurement_report_body)
