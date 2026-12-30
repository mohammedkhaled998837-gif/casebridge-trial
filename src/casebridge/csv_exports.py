"""CSV register export queries: entity -> (columns, SELECT).

Exports identify clients and members, so files are written 0600 by
csv_import.write_csv_export. Queries are fixed strings; entity
names come from this allowlist, never from user input.
"""

from .csv_register import register_queries
from .table_spec import export_queries

EXPORT_QUERIES: dict[str, tuple[tuple[str, ...], str]] = register_queries(
    """
persons: id full_name language household_size monthly_income_cents contact
staff: id name role languages capacity active
intakes: id person_id issue_area urgency status received_on summary
partners: id organisation contact issue_areas response_target_days active
volunteers: id full_name contact languages skills source status applied_on supervisor_id
  hours_per_week
programmes: id name issue_area description active
locations=outreach_locations: id name kind address area contact_name contact capacity step_free
  hearing_loop partner_id active note
board_members: id full_name role appointed_on term_ends_on active contact note
decisions=governance_decisions: id meeting_id title category status owner_staff_id
  owner_board_member_id due_on implemented_on
qa_actions: id review_id description owner_id due_on status completed_on
credentials=interpreter_credentials: id interpreter_id kind reference issued_on expires_on
  verified_on active
mous=partnership_mous: id partner_id title status starts_on ends_on signed_on review_on
commitments=mou_commitments: id mou_id side title owner_staff_id due_on status completed_on
    """
)

# Intakes carry their opponents in a side table. The export joins
# them back as the same '; '-separated cell import reads, so moving
# clinic by CSV never silently drops the conflict check's names.
# A ';' inside one opponent's name is escaped as '\;' (and '\' as
# '\\') so re-import keeps that opponent one party, not two.
# The export also names the person: person_id is only this clinic's
# number, so import remaps by person_name/person_contact to the
# same person under whatever id the receiving clinic gave them,
# instead of attaching the intake to whoever holds that id there.
EXPORT_QUERIES["intakes"] = (
    (
        "id",
        "person_id",
        "person_name",
        "person_contact",
        "issue_area",
        "urgency",
        "status",
        "received_on",
        "summary",
        "adverse_parties",
    ),
    "SELECT intakes.id, intakes.person_id, persons.full_name AS person_name,"
    " COALESCE(persons.contact, '') AS person_contact,"
    " intakes.issue_area, intakes.urgency, intakes.status, intakes.received_on,"
    " intakes.summary,"
    " COALESCE((SELECT group_concat("
    "replace(replace(full_name, '\\', '\\\\'), ';', '\\;'), '; ') FROM"
    " (SELECT full_name FROM adverse_parties"
    " WHERE intake_id = intakes.id ORDER BY id)), '') AS adverse_parties"
    " FROM intakes JOIN persons ON persons.id = intakes.person_id"
    " ORDER BY intakes.id",
)

from .equipment_common import export_queries as equipment_export_queries  # noqa: E402
from .equipment_specs import EQUIPMENT_SPECS  # noqa: E402
from .table_registry import DECLARED_TABLES  # noqa: E402

# Entities the CLI csv-export command offers: the base registers plus
# rounds 8-18, in declaration order. Later registers export through
# write_csv_export but were never added to the CLI choice list; the
# staged build keeps that list derived from this registry, not copied.
_DECLARED_TABLES = DECLARED_TABLES
_EXPORT_QUERIES_THROUGH_ROUND18 = {
    **EXPORT_QUERIES,
    **{
        entity: query
        for tables in _DECLARED_TABLES[:11]
        for entity, query in export_queries(tables).items()
    },
}
CLI_EXPORT_ENTITIES: tuple[str, ...] = tuple(_EXPORT_QUERIES_THROUGH_ROUND18)

EXPORT_QUERIES = {
    **_EXPORT_QUERIES_THROUGH_ROUND18,
    **{
        entity: query
        for tables in _DECLARED_TABLES[11:]
        for entity, query in export_queries(tables).items()
    },
    **{
        entity: query
        for _round, specs in EQUIPMENT_SPECS
        for entity, query in equipment_export_queries(specs).items()
    },
}

# Dated recovery / write-off movements export beside the
# disbursement register they belong to, so the days behind an
# as-of report are never only inside the database. No private
# detail: kind, amount and day only.
EXPORT_QUERIES["disbursement_movements"] = (
    ("id", "disbursement_id", "kind", "amount_cents", "moved_on"),
    "SELECT id, disbursement_id, kind, amount_cents, moved_on"
    " FROM disbursement_movements ORDER BY id",
)

# Columns that arrived by later ALTER (petty void day at v48,
# decision reversal at v49) are not in the v15/v18 declarations, so
# these registers are stated here in full, with the same columns in
# the same order the derivation produced.
EXPORT_QUERIES["petty_transactions"] = (
    (
        "id",
        "float_id",
        "kind",
        "category",
        "amount_cents",
        "occurred_on",
        "staff_id",
        "status",
        "voided_on",
    ),
    "SELECT id, float_id, kind, category, amount_cents, occurred_on,"
    " staff_id, status, voided_on FROM petty_transactions ORDER BY id",
)
EXPORT_QUERIES["matter_disbursements"] = (
    (
        "id",
        "matter_id",
        "category",
        "amount_cents",
        "incurred_on",
        "requested_by_staff_id",
        "status",
        "approved_by_staff_id",
        "decided_on",
        "paid_on",
        "payment_reversed_on",
        "decision_reversed_on",
        "reversed_decision",
        "recovered_cents",
        "recovery_due_on",
    ),
    "SELECT id, matter_id, category, amount_cents, incurred_on,"
    " requested_by_staff_id, status, approved_by_staff_id, decided_on,"
    " paid_on, payment_reversed_on, decision_reversed_on,"
    " reversed_decision, recovered_cents, recovery_due_on"
    " FROM matter_disbursements ORDER BY id",
)
EXPORT_QUERIES["client_expense_claims"] = (
    (
        "id",
        "person_id",
        "matter_id",
        "category",
        "amount_cents",
        "expense_on",
        "status",
        "decided_by_staff_id",
        "decided_on",
        "paid_on",
        "payment_reversed_on",
        "decision_reversed_on",
        "reversed_decision",
    ),
    "SELECT id, person_id, matter_id, category, amount_cents, expense_on,"
    " status, decided_by_staff_id, decided_on, paid_on,"
    " payment_reversed_on, decision_reversed_on, reversed_decision"
    " FROM client_expense_claims ORDER BY id",
)

# Columns that arrived by later ALTER (donation refund day at v45,
# supplier-invoice approval/dispute days and purchase-order
# cancellation day at v50) are not in the v13/v15 declarations, so
# these registers are stated here in full, with the same columns in
# the same order the derivation produced.
EXPORT_QUERIES["donations"] = (
    (
        "id",
        "donor_id",
        "appeal_id",
        "pledge_id",
        "reference",
        "amount_cents",
        "received_on",
        "method",
        "restriction",
        "gift_aid_declared",
        "status",
        "thanked_on",
        "refunded_on",
    ),
    "SELECT id, donor_id, appeal_id, pledge_id, reference, amount_cents,"
    " received_on, method, restriction, gift_aid_declared, status,"
    " thanked_on, refunded_on FROM donations ORDER BY id",
)
EXPORT_QUERIES["supplier_invoices"] = (
    (
        "id",
        "purchase_order_id",
        "invoice_ref",
        "amount_cents",
        "received_on",
        "due_on",
        "status",
        "approved_by_staff_id",
        "approved_on",
        "paid_on",
        "disputed_on",
        "dispute_returned_on",
    ),
    "SELECT id, purchase_order_id, invoice_ref, amount_cents, received_on,"
    " due_on, status, approved_by_staff_id, approved_on, paid_on,"
    " disputed_on, dispute_returned_on FROM supplier_invoices ORDER BY id",
)
EXPORT_QUERIES["purchase_orders"] = (
    (
        "id",
        "supplier_id",
        "contract_id",
        "title",
        "category",
        "amount_cents",
        "requested_by_staff_id",
        "approved_by_staff_id",
        "status",
        "ordered_on",
        "received_on",
        "cancelled_on",
    ),
    "SELECT id, supplier_id, contract_id, title, category, amount_cents,"
    " requested_by_staff_id, approved_by_staff_id, status, ordered_on,"
    " received_on, cancelled_on FROM purchase_orders ORDER BY id",
)
