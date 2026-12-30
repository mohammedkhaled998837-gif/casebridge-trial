"""Round-7 export tables (impact/wellbeing/interpreter-QA/partnerships)."""

from .transfer_common import table_columns

TABLE_COLUMNS_PEOPLE: dict[str, tuple[str, ...]] = table_columns(
    """
impact_outcomes: id title level parent_id objective_id description status created_at updated_at
impact_indicators: id outcome_id name unit direction baseline_value target_value method frequency
  active created_at updated_at
impact_measurements: id indicator_id period_start period_end value sample_size note created_at
impact_evidence: id outcome_id kind title source period_start period_end strength summary created_at
wellbeing_checkins: id staff_id checked_on energy workload support note created_at
caseload_reviews: id reviewed_on reviewer_staff_id status note created_at updated_at
caseload_actions: id review_id matter_id from_staff_id to_staff_id reason status completed_on
  created_at updated_at
interpreter_credentials: id interpreter_id kind reference issued_on expires_on verified_on active
  created_at updated_at
interpreter_reviews: id interpreter_id reviewed_on reviewer_staff_id accuracy terminology conduct
  result note created_at
interpreter_feedback: id interpreter_id received_on category severity status resolved_on
  resolution created_at updated_at
partnership_mous: id partner_id title status starts_on ends_on signed_on review_on scope
  created_at updated_at
mou_commitments: id mou_id side title owner_staff_id due_on status completed_on evidence_note
  created_at updated_at
joint_protocols: id mou_id title area steps response_days version review_on active created_at
  updated_at
    """
)
