"""Suppliers and contracts: the register side of procurement.

Operations only, money in integer cents. Contracts carry notice
periods so renewal decisions are not missed: the notice deadline is
derived (ends_on minus notice_days), never entered separately.
Purchase orders and invoices live in procurement_orders.
"""

from datetime import date, timedelta

from . import helpers, history, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

SUPPLIER_CATEGORIES = tuple(
    "interpreters premises technology stationery training professional_services other".split()
)
SUPPLIER_STATUSES = validation.ACTIVE_PAUSED_ENDED
CONTRACT_STATUSES = ("draft", "active", "notice_given", "ended")


def supplier_detail(conn: Conn, supplier_id: int) -> Record:
    supplier = helpers.row_dict(helpers.get_row(conn, "suppliers", supplier_id))
    supplier["open_purchase_orders"] = helpers.row_count(
        conn,
        "purchase_orders WHERE supplier_id = ? AND status IN ('draft', 'approved', 'received')",
        (supplier_id,),
    )
    supplier["active_contracts"] = helpers.row_count(
        conn,
        "supplier_contracts WHERE supplier_id = ? AND status IN ('active', 'notice_given')",
        (supplier_id,),
    )
    supplier["paid_cents"] = int(
        helpers.must_row(
            conn,
            "SELECT COALESCE(SUM(i.amount_cents), 0) FROM supplier_invoices i"
            " JOIN purchase_orders p ON p.id = i.purchase_order_id"
            " WHERE p.supplier_id = ? AND i.status = 'paid'",
            (supplier_id,),
        )[0]
    )
    return supplier


def add_supplier(
    store: Store,
    actor: str,
    *,
    name: str,
    category: str = "other",
    contact: str = "",
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    name = validation.require_text(name, "name")
    category = validation.require_choice(category, "category", SUPPLIER_CATEGORIES)
    contact = validation.optional_text(contact, "contact", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        duplicate = helpers.first_row(
            conn,
            "SELECT id FROM suppliers WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        )
        if duplicate is not None:
            raise RuleError(f"supplier {name!r} already exists as supplier {duplicate[0]}")
        supplier_id = helpers.insert_fields(
            conn,
            "suppliers",
            name=name,
            normalized_name=validation.normalize_name(name),
            category=category,
            contact=contact,
            note=note,
        )
        return audited(
            conn, actor, "supplier.add", "suppliers", supplier_id, supplier_detail, name[:120]
        )


def transition_supplier(store: Store, actor: str, supplier_id: int, *, to_status: str) -> Record:
    actor = helpers.require_actor(actor)
    to_status = validation.require_choice(to_status, "status", SUPPLIER_STATUSES)
    with store.write() as conn:
        supplier = helpers.get_row(conn, "suppliers", supplier_id)
        if supplier["status"] == to_status:
            raise StateError(f"supplier {supplier_id} is already {to_status}")
        if supplier["status"] == "ended":
            raise StateError(f"supplier {supplier_id} has ended; cannot reactivate")
        if to_status == "ended":
            detail = supplier_detail(conn, supplier_id)
            if detail["open_purchase_orders"] or detail["active_contracts"]:
                raise RuleError(
                    "supplier has open purchase orders or active contracts;"
                    " close those before ending the supplier"
                )
        history.remember(conn, "suppliers", supplier)
        helpers.update_fields(conn, "suppliers", supplier_id, status=to_status)
        return audited(
            conn, actor, "supplier.transition", "suppliers", supplier_id, supplier_detail, to_status
        )


list_suppliers = listing.detail_lister(
    "suppliers|name, id|status:str? category:str?",
    supplier_detail,
    (
        ("choice", "status", "status", SUPPLIER_STATUSES),
        ("choice", "category", "category", SUPPLIER_CATEGORIES),
    ),
)


def contract_detail(conn: Conn, contract_id: int, *, as_of: date | None = None) -> Record:
    contract = helpers.row_dict(helpers.get_row(conn, "supplier_contracts", contract_id))
    day = as_of or date.today()
    history.restore(conn, "supplier_contracts", contract, day)
    if contract["ended_on"] and contract["ended_on"] > day.isoformat():
        contract.update(
            status="notice_given" if contract["notice_given_on"] else "active", ended_on=None
        )
    if contract["notice_given_on"] and contract["notice_given_on"] > day.isoformat():
        contract.update(status="active", notice_given_on=None)
    ends = date.fromisoformat(helpers.row_text(contract, "ends_on"))
    notice_deadline = ends - timedelta(days=int(contract["notice_days"]))
    contract["notice_deadline_on"] = notice_deadline.isoformat()
    contract["days_to_end"] = (ends - day).days
    contract["notice_overdue"] = bool(
        contract["status"] == "active" and contract["auto_renew"] and day > notice_deadline
    )
    contract["notice_due_soon"] = bool(
        contract["status"] == "active" and day <= notice_deadline <= day + timedelta(days=30)
    )
    contract["auto_renew"] = bool(contract["auto_renew"])
    return contract


def add_contract(
    store: Store,
    actor: str,
    *,
    supplier_id: int,
    title: str,
    starts_on: object,
    ends_on: object,
    notice_days: int = 30,
    annual_value_cents: int = 0,
    auto_renew: bool = False,
    owner_staff_id: int | None = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    title = validation.require_text(title, "title")
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends <= starts:
        raise ValidationError("ends_on must be after starts_on")
    notice_days, annual_value_cents = helpers.int_pair(
        notice_days, "notice_days", 0, 730, annual_value_cents, "annual_value_cents", 0, 10**12
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        supplier = helpers.get_row(conn, "suppliers", supplier_id)
        if supplier["status"] == "ended":
            raise RuleError(f"supplier {supplier_id} has ended")
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            helpers.require_active(owner, "staff", owner_staff_id)
        contract_id = helpers.insert_fields(
            conn,
            "supplier_contracts",
            supplier_id=supplier_id,
            title=title,
            starts_on=starts.isoformat(),
            ends_on=ends.isoformat(),
            notice_days=notice_days,
            annual_value_cents=annual_value_cents,
            auto_renew=1 if auto_renew else 0,
            owner_staff_id=owner_staff_id,
            note=note,
        )
        return audited(
            conn,
            actor,
            "contract.add",
            "supplier_contracts",
            contract_id,
            contract_detail,
            f"supplier={supplier_id}",
        )


def transition_contract(
    store: Store, actor: str, contract_id: int, *, to_status: str, on: object = None, note: str = ""
) -> Record:
    """Activate, give notice (late notice needs a note), or end a contract."""
    actor, to_status, day, note = helpers.transition_inputs(
        actor, to_status, ("active", "notice_given", "ended"), on, note, "status/on/note"
    )
    validation.require_not_future(day, "on")
    with store.write() as conn:
        contract = helpers.get_row(conn, "supplier_contracts", contract_id)
        current = helpers.row_text(contract, "status")
        allowed = {
            "draft": ("active", "ended"),
            "active": ("notice_given", "ended"),
            "notice_given": ("ended",),
            "ended": (),
        }[current]
        if to_status not in allowed:
            raise StateError(f"contract {contract_id} is {current}; cannot move to {to_status}")
        detail = contract_detail(conn, contract_id, as_of=day)
        if (
            to_status == "notice_given"
            and day > date.fromisoformat(helpers.row_text(detail, "notice_deadline_on"))
            and not note
        ):
            raise ValidationError(
                "notice is past the notice deadline; a note recording the"
                " supplier's agreement is required"
            )
        if (
            to_status == "ended"
            and current == "active"
            and day < date.fromisoformat(helpers.row_text(contract, "ends_on"))
            and not note
        ):
            raise ValidationError("ending a contract early requires a note")
        history.remember(conn, "supplier_contracts", contract, day)
        helpers.update_fields(
            conn,
            "supplier_contracts",
            contract_id,
            status=to_status,
            notice_given_on=helpers.keep_unless(day.isoformat(), to_status, "notice_given"),
            ended_on=helpers.keep_unless(day.isoformat(), to_status, "ended"),
            note=helpers.keep_empty(note),
        )
        return audited(
            conn,
            actor,
            "contract.transition",
            "supplier_contracts",
            contract_id,
            contract_detail,
            to_status,
            as_of=day,
        )


list_contracts = listing.detail_lister(
    "supplier_contracts|ends_on, id|supplier_id:int? status:str? as_of:object",
    contract_detail,
    (
        ("day", "as_of"),
        ("parent", "supplier_id", "supplier_id", "suppliers"),
        ("choice", "status", "status", CONTRACT_STATUSES),
    ),
)


def _runs_on(contract: Record, day: date) -> bool:
    """From its first day to its last, or on past it when it renews itself."""
    if contract["status"] not in ("active", "notice_given"):
        return False
    renews = contract["auto_renew"] and contract["status"] == "active"
    return str(contract["starts_on"]) <= day.isoformat() and (
        renews or int(contract["days_to_end"]) >= 0
    )


def contracts_report_rows(store: Store, day: date) -> Record:
    """Contract posture used by the procurement report."""
    contracts = list_contracts(store, as_of=day)
    active = [c for c in contracts if _runs_on(c, day)]
    return {
        "active_contracts": active,
        "notice_overdue": [c for c in contracts if c["notice_overdue"]],
        "notice_due_soon": [c for c in contracts if c["notice_due_soon"]],
        "ending_90d": [c for c in active if 0 <= int(c["days_to_end"]) <= 90],
        "annual_value_cents": sum(int(c["annual_value_cents"]) for c in active),
    }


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
