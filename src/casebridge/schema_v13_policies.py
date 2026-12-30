"""Schema migration v13: absence cover, correspondence, policies, procurement.

Operations only. Absence records coordinate cover for clinic work and
store no medical detail. The correspondence log tracks handling of
items, not their legal substance. The policy register is document
control for the clinic's own procedures. Procurement records supplier
contracts, purchase orders and invoices in integer cents. The
supplier-invoice approval/dispute days and the purchase-order
cancellation day are not declared here: they arrived at v50 as
ALTERs, so this v13 step stays as it was; their register and
transfer columns are declared explicitly beside those derivations."""

from .table_spec import Table, migrations, parse_tables

TABLES_V13: tuple[Table, ...] = parse_tables(
    """
staff_absences private=kind,decision_note,note
  staff_id>@staff kind=annual starts_on! ends_on! status=requested cover_staff_id>@staff?
    approver_staff_id>@staff? decided_on decision_note= note=
  index idx_staff_absences(staff_id, status, starts_on)
  index idx_staff_absences_cover(cover_staff_id, status)
absence_handover_items private=evidence entity=handover_items
  absence_id>@staff_absences matter_id>@matters? title! due_on status=open evidence= completed_on
  index idx_handover_items(absence_id, status, due_on)
correspondence_items private=counterparty,subject,response_note
  direction! channel=post counterparty! subject! reference= matter_id>@matters?
    person_id>@persons? item_on! assigned_staff_id>@staff? response_due_on status=logged
    responded_on response_note= confidentiality=standard
  index idx_correspondence(status, response_due_on)
  index idx_correspondence_matter(matter_id, item_on)
policies private=summary,retire_reason
  code! title! category=operations version_label=1.0 owner_staff_id>@staff? status=draft summary=
    effective_on review_due_on approved_by_staff_id>@staff? approved_on supersedes_id>@policies?
    retire_reason=
  index idx_policies(code, status, review_due_on)
  constraint UNIQUE (code, version_label)
policy_acknowledgements private=
  policy_id>@policies staff_id>@staff acknowledged_on!
  index idx_policy_acks(policy_id, acknowledged_on)
  constraint UNIQUE (policy_id, staff_id)
suppliers private=normalized_name,note
  name! normalized_name!u category=other contact= status=active note=
  index idx_suppliers(status, category)
supplier_contracts
  supplier_id>@suppliers title! starts_on! ends_on! notice_days#30 annual_value_cents#0
    auto_renew#0 owner_staff_id>@staff? status=draft notice_given_on ended_on note=
  index idx_supplier_contracts(supplier_id, status, ends_on)
purchase_orders
  supplier_id>@suppliers contract_id>@supplier_contracts? title! category=other amount_cents#
    requested_by_staff_id>@staff approved_by_staff_id>@staff? status=draft ordered_on received_on
    note=
  index idx_purchase_orders(supplier_id, status)
supplier_invoices private=variance_note,dispute_note
  purchase_order_id>@purchase_orders invoice_ref! amount_cents# received_on! due_on!
    status=received approved_by_staff_id>@staff? paid_on
    variance_note= dispute_note=
  index idx_supplier_invoices(status, due_on)
"""
)


MIGRATIONS_13: dict[int, list[str]] = {13: migrations(TABLES_V13)}
