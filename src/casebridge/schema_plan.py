"""Schema migration v7: strategy/KPIs, risk register, premises, digital inclusion.

All operational administration: plans and measures describe the
service, never client cases; digital-session attendees may be recorded
without a person record so drop-in support stays low-barrier.
"""

from .table_spec import Table, migrations, parse_tables

TABLES_V7: tuple[Table, ...] = parse_tables(
    """
strategic_plans private= no_register
  title! period_start! period_end! status=draft mission= approved_on
strategic_objectives private= no_register
  plan_id>@strategic_plans title! theme=access owner_staff_id>@staff?
    status=not_started progress_pct#0 due_on note=
  index idx_objectives_plan(plan_id, status)
kpis private= no_register
  objective_id>@strategic_objectives? name! unit=count direction=higher
    baseline_value% target_value%! frequency=quarterly owner_staff_id>@staff? active#1
kpi_measurements private= no_register no_updated
  kpi_id>@kpis period_start! period_end! value%! note=
  index idx_kpi_meas(kpi_id, period_end)
  constraint UNIQUE (kpi_id, period_start, period_end)
risks private= no_register
  title! category=operational description= likelihood# impact# residual_likelihood#?
    residual_impact#? owner_staff_id>@staff? status=open review_on closed_on
    closure_note=
  index idx_risks_status(status, review_on)
risk_actions private= no_register
  risk_id>@risks title! owner_staff_id>@staff? due_on status=open completed_on note=
  index idx_risk_actions(risk_id, status, due_on)
premises private= no_register
  name! normalized_name!u address= tenure=lease lease_start lease_end
    monthly_cost_cents#0 rooms#0 step_free#0 landlord_contact= active#1 note=
premises_checks private= no_register
  premises_id>@premises kind! due_on! done_on result next_due_on contractor=
    cost_cents#0 note=
  index idx_premises_checks(premises_id, done_on, due_on)
maintenance_jobs private= no_register
  premises_id>@premises title! priority=routine status=reported reported_on! due_on
    completed_on contractor= estimated_cents#0 actual_cents#? note=
  index idx_maintenance(premises_id, status, due_on)
digital_sessions private= no_register
  title! topic=basics starts_at! ends_at! premises_id>@premises? lead_staff_id>@staff?
    capacity#10 status=planned cancel_reason= note=
  index idx_digital_sessions(status, starts_at)
digital_attendees private= no_register
  session_id>@digital_sessions person_id>@persons? display_name= attended#0
    skill_before#? skill_after#? device_id= device_returned_on goal=
  index idx_digital_attendees(session_id, attended)
    """
)

MIGRATIONS_7: dict[int, list[str]] = {7: migrations(TABLES_V7)}
