"""Round-5 export tables (outreach/QA/safeguarding/governance)."""

from .transfer_common import table_columns

TABLE_COLUMNS_GOV: dict[str, tuple[str, ...]] = table_columns(
    """
outreach_locations: id name normalized_name kind address area contact_name contact capacity
  step_free hearing_loop partner_id active note created_at updated_at
outreach_visits: id location_id session_id title starts_at ends_at status lead_staff_id
  driver_staff_id vehicle travel_minutes expected_attendance actual_attendance mileage_km
  equipment cancel_reason note created_at updated_at
qa_reviews: id matter_id reviewer_id review_type status scheduled_on started_on completed_on
  overall summary created_at updated_at
qa_review_items: id review_id item_key label result note created_at updated_at
qa_actions: id review_id description owner_id due_on status completed_on completion_note
  created_at updated_at
safeguarding_incidents: id reference category severity status reported_on reported_by assigned_to
  matter_id location_id session_id summary immediate_action due_on external_referral
  external_referral_on closed_on outcome created_at updated_at
board_members: id full_name normalized_name role appointed_on term_ends_on active contact note
  created_at updated_at
governance_meetings: id title kind starts_at ends_at location status quorum_required
  minutes_status cancel_reason created_at updated_at
meeting_attendance: id meeting_id board_member_id attendance conflict_declared conflict_note
  created_at updated_at
governance_decisions: id meeting_id title decision category status owner_staff_id
  owner_board_member_id due_on implemented_on implementation_note created_at updated_at
    """
)
