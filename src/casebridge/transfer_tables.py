"""Export table/column allowlist, in foreign-key insert order."""

from .table_spec import transfer_columns
from .transfer_common import table_columns

TABLE_COLUMNS: dict[str, tuple[str, ...]] = table_columns(
    """
staff: id name role languages capacity active created_at
interpreters: id name languages modes active created_at
persons: id full_name normalized_name language contact household_size monthly_income_cents
  created_at
intakes: id person_id issue_area urgency summary status received_on screener_id eligibility
  eligibility_note conflict_status conflict_note decision_reason created_at updated_at
adverse_parties: id intake_id full_name normalized_name
matters: id intake_id person_id issue_area title status priority lead_staff_id forum reference
  opened_on closed_on close_reason created_at updated_at outcome_code outcome_recorded_on
deadline_rules: id matter_id title kind owner_id interval_days anchor_on end_on max_occurrences
  status created_at updated_at
deadlines: id matter_id title kind due_on owner_id status completed_on note created_at rule_id
  occurrence parent_deadline_id
waitlist_entries: id intake_id queue status enqueued_on offered_on offer_expires_on
  decision_reason created_at updated_at
appointments: id matter_id intake_id person_id staff_id interpreter_id starts_at ends_at mode
  location purpose status created_at
checklist_templates: id name normalized_name issue_area description active created_at updated_at
checklist_template_items: id template_id name required sort_order created_at
documents: id matter_id name required status received_on verified_by waive_reason created_at
  template_item_id
partners: id organisation normalized_name contact issue_areas response_target_days active
  created_at updated_at
referrals: id intake_id matter_id organisation reason status sent_on follow_up_on outcome
  created_at partner_id
referral_followups: id referral_id due_on note status completed_on outcome created_at
clinic_sessions: id title issue_area mode location starts_at ends_at capacity status created_at
  updated_at
session_staff: id session_id staff_id role created_at
session_interpreters: id session_id interpreter_id language created_at
session_bookings: id session_id person_id intake_id matter_id status booked_on waitlist_position
  outcome_note created_at updated_at
programmes: id name normalized_name issue_area description active created_at updated_at
volunteers: id full_name normalized_name contact languages skills status source applied_on
  supervisor_id hours_per_week started_on exited_on exit_reason created_at updated_at
volunteer_trainings: id volunteer_id kind course status scheduled_on completed_on expires_on
  trainer_id note created_at updated_at
volunteer_supervisions: id volunteer_id supervisor_id held_on next_due_on outcome note created_at
volunteer_hours: id volunteer_id worked_on minutes activity programme_id note created_at
grants: id programme_id funder reference amount_cents currency status applied_on starts_on ends_on
  reporting_due_on note created_at updated_at
grant_budgets: id grant_id category allocated_cents created_at updated_at
grant_expenses: id grant_id category amount_cents spent_on description approved_by voided
  void_reason voided_on posted_on corrects_id created_at
feedback_surveys: id title programme_id issue_area status opens_on closes_on response_target
  created_at updated_at
feedback_responses: id survey_id token_hash submitted_on channel language issue_area overall
  access communication respect would_recommend comment created_at
retention_policies: id record_type retain_months action description active created_at updated_at
grant_payments: id grant_id amount_cents due_on received_on reference note created_at updated_at
retention_items: id record_type entity_id trigger_on retain_until status legal_hold hold_reason
  hold_placed_by hold_placed_on hold_released_on archived_on destroyed_on destruction_method
  approved_by note created_at updated_at
    """
)

# Insert order respects foreign keys; round-5 tables come last
# because they reference staff/matters/partners/sessions.
from .equipment_common import transfer_columns as equipment_transfer_columns  # noqa: E402
from .equipment_specs import EQUIPMENT_SPECS  # noqa: E402
from .table_registry import DECLARED_TABLES, TRANSFER_ORDER_V15  # noqa: E402
from .transfer_tables_gov import TABLE_COLUMNS_GOV  # noqa: E402
from .transfer_tables_people import TABLE_COLUMNS_PEOPLE  # noqa: E402
from .transfer_tables_plan import TABLE_COLUMNS_PLAN  # noqa: E402

_ROUND_SOURCES = tuple(
    (tables, TRANSFER_ORDER_V15 if round_no == 14 else ())
    for round_no, tables in enumerate(DECLARED_TABLES, start=8)
)
TABLE_COLUMNS = {
    **TABLE_COLUMNS,
    **TABLE_COLUMNS_GOV,
    **TABLE_COLUMNS_PLAN,
    **TABLE_COLUMNS_PEOPLE,
    **{
        table: columns
        for tables, order in _ROUND_SOURCES
        for table, columns in transfer_columns(tables, order).items()
    },
    **{
        table: columns
        for _round, specs in EQUIPMENT_SPECS
        for table, columns in equipment_transfer_columns(specs).items()
    },
    # Applied import markers travel with the data they describe.
    "applied_import_files": ("id", "entity", "file_id", "imported", "created_at"),
    # The database's one saved clinic currency travels with its amounts.
    "clinic_currency": ("id", "currency"),
    # Dated recovery / write-off movements travel with the
    # disbursements they belong to, after them in insert order, so
    # a restored clinic's as-of reports keep each movement's day.
    "gift_aid_movements": (
        "id",
        "claim_id",
        "donation_id",
        "kind",
        "amount_cents",
        "moved_on",
        "created_at",
    ),
    "status_changes": ("id", "register", "row_id", "previous_values", "changed_on", "created_at"),
    "disbursement_movements": (
        "id",
        "disbursement_id",
        "kind",
        "amount_cents",
        "moved_on",
        "created_at",
        "updated_at",
    ),
    # Columns that arrived by later ALTER (petty void day at v48,
    # decision reversal at v49) are not in the v15/v18 declarations,
    # so their transfer columns are stated here in full, in the same
    # order the derivation produced: a restored clinic keeps the
    # void and reversal days behind its as-of reports.
    "petty_transactions": (
        "id",
        "float_id",
        "kind",
        "category",
        "amount_cents",
        "occurred_on",
        "staff_id",
        "description",
        "receipt_ref",
        "status",
        "void_reason",
        "voided_on",
        "posted_on",
        "corrects_id",
        "note",
        "created_at",
        "updated_at",
    ),
    "matter_disbursements": (
        "id",
        "matter_id",
        "category",
        "description",
        "payee",
        "amount_cents",
        "incurred_on",
        "requested_by_staff_id",
        "status",
        "approved_by_staff_id",
        "decided_on",
        "decision_note",
        "paid_on",
        "payment_reversed_on",
        "decision_reversed_on",
        "reversed_decision",
        "recovered_cents",
        "recovery_due_on",
        "note",
        "created_at",
        "updated_at",
    ),
    # Columns that arrived by later ALTER (donation refund day at
    # v45, supplier-invoice approval/dispute days and purchase-order
    # cancellation day at v50) are not in the v13/v15 declarations,
    # so their transfer columns are stated here in full, in the same
    # order the derivation produced.
    "donations": (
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
        "refund_reason",
        "note",
        "created_at",
        "updated_at",
    ),
    "supplier_invoices": (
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
        "variance_note",
        "dispute_note",
        "created_at",
        "updated_at",
    ),
    "purchase_orders": (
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
        "note",
        "created_at",
        "updated_at",
    ),
    "client_expense_claims": (
        "id",
        "person_id",
        "matter_id",
        "category",
        "description",
        "amount_cents",
        "expense_on",
        "receipt_ref",
        "status",
        "decided_by_staff_id",
        "decided_on",
        "decision_note",
        "paid_on",
        "payment_reversed_on",
        "decision_reversed_on",
        "reversed_decision",
        "note",
        "created_at",
        "updated_at",
    ),
}
