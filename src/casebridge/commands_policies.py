"""Round-12 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import absence, correspondence, policies, procurement, procurement_orders
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (absence, """
        absence-request: request staff absence with optional cover
        absence-decide: approve/decline an absence (supervisor, never self)
        absence-transition: cancel or complete an absence
        absence-list: list absences with cover impact
        handover-add=add_handover_item: add a handover item to an absence
        handover-resolve=resolve_handover_item: complete/waive a handover item with evidence
        | required evidence
        report-absence: absence cover, uncovered and handover posture
        """),
    (correspondence, """
        correspondence-add=add_item: log an inbound/outbound correspondence item
        correspondence-assign=assign_item: assign correspondence to a staff member
        correspondence-transition=transition_item: move correspondence through its handling states
        correspondence-list=list_items: list correspondence items
        report-correspondence: overdue responses and unassigned inbound items
        """),
    (policies, """
        policy-add: add a draft policy version to the register
        policy-submit: submit a draft policy for review
        policy-approve: approve a policy (never the owner); supersedes prior version
        | required review_due_on
        policy-retire: retire a policy with a recorded reason
        policy-review=record_review: record a completed review and next review date
        policy-acknowledge: record a staff acknowledgement of an active policy
        policy-list: list policies with acknowledgement coverage
        report-policies: policy review dates and acknowledgement gaps
        """),
    (procurement, """
        supplier-add: add a supplier to the register
        supplier-transition: pause/reactivate/end a supplier
        supplier-list: list suppliers with open orders and paid totals
        contract-add: add a supplier contract with a notice period
        | keep notice_days,annual_value_cents
        contract-transition: activate/give notice/end a supplier contract
        contract-list: list supplier contracts with notice deadlines
        """),
    (procurement_orders, """
        purchase-order-add: raise a draft purchase order
        purchase-order-approve: approve a purchase order (never the requester)
        purchase-order-transition: mark a purchase order received or cancelled
        purchase-order-list: list purchase orders with invoiced/paid totals
        invoice-add: record a supplier invoice against a purchase order
        invoice-transition: approve/pay/dispute a supplier invoice
        invoice-list: list supplier invoices
        report-procurement: contracts, commitments and invoice posture
        """),
)
# fmt: on
