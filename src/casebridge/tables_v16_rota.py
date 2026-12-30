"""Schema migration v16: rota, onboarding, workplace safety, backups.

Operations only. The duty rota records who covers which shift and
approved swaps; it does not calculate pay. Onboarding tracks a new
staff member's induction tasks and probation reviews. The workplace
safety log records incidents and near misses affecting staff,
volunteers and visitors (distinct from the restricted safeguarding
log, which concerns clients); medical detail is never stored and
whether an incident must be reported externally is a flag recorded
by staff, never a determination made by Casebridge. The backup
register records backup jobs, their runs and restore tests for IT
systems; backup contents, credentials and secrets are never stored.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V16: tuple[Table, ...] = parse_tables(
    """
rota_periods
  code!u title! team=clinic starts_on! ends_on! required_per_day#1 status=draft published_on
    closed_on note=
  index idx_rota_periods(status, starts_on)
rota_shifts
  period_id>@rota_periods staff_id>@staff shift_date! start_minute# end_minute# kind=duty
    status=assigned note=
  index idx_rota_shifts(period_id, shift_date)
  index idx_rota_shifts_staff(staff_id, shift_date)
rota_swaps private=reason,decision_note
  shift_id>@rota_shifts from_staff_id>@staff to_staff_id>@staff reason= status=requested
    decided_by_staff_id>@staff? decided_on decision_note=
  index idx_rota_swaps(status, shift_id)
onboarding_cases private=outcome_note,note
  staff_id>@staff buddy_staff_id>@staff? manager_staff_id>@staff? start_on! probation_ends_on!
    status=in_progress completed_on outcome_note= note=
  index idx_onboarding_cases(status, probation_ends_on)
onboarding_tasks private=evidence_note,waived_reason,sort_order
  case_id>@onboarding_cases code! title! category=induction mandatory#1 due_on! status=pending
    completed_on completed_by_staff_id>@staff? evidence_note= waived_reason= sort_order#0
  index idx_onboarding_tasks(case_id, status, due_on)
  constraint UNIQUE (case_id, code)
probation_reviews private=summary
  case_id>@onboarding_cases kind=day_30 due_on! reviewer_staff_id>@staff status=scheduled held_on
    outcome= summary= new_probation_ends_on
  index idx_probation_reviews(status, due_on)
safety_incidents private=location_detail,description,closure_note,note
  reference!u kind=near_miss severity=low occurred_on! reported_on! reported_by_staff_id>@staff
    premises_id>@premises? location_detail= description! status=reported
    investigator_staff_id>@staff? external_report_required#0 external_reported_on closed_on
    closure_note= note=
  index idx_safety_incidents(status, occurred_on)
safety_actions private=completion_note
  incident_id>@safety_incidents title! owner_staff_id>@staff due_on! status=open completed_on
    completion_note=
  index idx_safety_actions(status, due_on)
backup_jobs
  system_id>@it_systems code! name! frequency=daily retention_days#30 encrypted#0
    owner_staff_id>@staff? restore_test_interval_days#90 status=active last_restore_test_on note=
  index idx_backup_jobs(status, system_id)
  constraint UNIQUE (system_id, code)
backup_runs private=checksum_ref,failure_reason,note
  job_id>@backup_jobs started_on! status=success size_bytes#0 duration_minutes#0 checksum_ref=
    failure_reason= note=
  index idx_backup_runs(job_id, started_on)
restore_tests
  job_id>@backup_jobs run_id>@backup_runs? tested_on! tester_staff_id>@staff status=passed
    duration_minutes#0 records_verified#0 note=
  index idx_restore_tests(job_id, tested_on)
"""
)
