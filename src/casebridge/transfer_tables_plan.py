"""Round-6 export tables (strategy/risks/premises/digital)."""

from .transfer_common import table_columns

TABLE_COLUMNS_PLAN: dict[str, tuple[str, ...]] = table_columns(
    """
strategic_plans: id title period_start period_end status mission approved_on created_at updated_at
strategic_objectives: id plan_id title theme owner_staff_id status progress_pct due_on note
  created_at updated_at
kpis: id objective_id name unit direction baseline_value target_value frequency owner_staff_id
  active created_at updated_at
kpi_measurements: id kpi_id period_start period_end value note created_at
risks: id title category description likelihood impact residual_likelihood residual_impact
  owner_staff_id status review_on closed_on closure_note created_at updated_at
risk_actions: id risk_id title owner_staff_id due_on status completed_on note created_at updated_at
premises: id name normalized_name address tenure lease_start lease_end monthly_cost_cents rooms
  step_free landlord_contact active note created_at updated_at
premises_checks: id premises_id kind due_on done_on result next_due_on contractor cost_cents note
  created_at updated_at
maintenance_jobs: id premises_id title priority status reported_on due_on completed_on contractor
  estimated_cents actual_cents note created_at updated_at
digital_sessions: id title topic starts_at ends_at premises_id lead_staff_id capacity status
  cancel_reason note created_at updated_at
digital_attendees: id session_id person_id display_name attended skill_before skill_after
  device_id device_returned_on goal created_at updated_at
    """
)
