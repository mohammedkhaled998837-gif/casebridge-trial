"""Schema migrations v4-v5 (volunteers/funding/feedback/retention, payments)."""

from .table_spec import Table, migrations, parse_tables

TABLES_V4: tuple[Table, ...] = parse_tables(
    """
volunteers private= no_register
  full_name! normalized_name! contact= languages= skills= status=applicant source=
    applied_on! supervisor_id>@staff? hours_per_week#0 started_on exited_on
    exit_reason=
  index idx_volunteers_status(status, applied_on)
volunteer_trainings private= no_register
  volunteer_id>@volunteers kind! course! status=scheduled scheduled_on completed_on
    expires_on trainer_id>@staff? note=
  index idx_vol_training(volunteer_id, kind, status)
volunteer_supervisions private= no_register no_updated
  volunteer_id>@volunteers supervisor_id>@staff held_on! next_due_on
    outcome=satisfactory note=
  index idx_vol_supervision(volunteer_id, held_on)
volunteer_hours private= no_register no_updated
  volunteer_id>@volunteers worked_on! minutes# activity! programme_id>@programmes?
    note=
  index idx_vol_hours(volunteer_id, worked_on)
programmes private= no_register
  name! normalized_name!u issue_area description= active#1
grants private= no_register
  programme_id>@programmes funder! reference= amount_cents# currency=USD
    status=applied applied_on starts_on ends_on reporting_due_on note=
  index idx_grants_programme(programme_id, status)
grant_budgets private= no_register
  grant_id>@grants category! allocated_cents#
  constraint UNIQUE (grant_id, category)
grant_expenses private= no_register no_updated
  grant_id>@grants category! amount_cents# spent_on! description! approved_by>@staff?
    voided#0 void_reason= voided_on
  index idx_grant_expenses(grant_id, category, spent_on)
feedback_surveys private= no_register
  title! programme_id>@programmes? issue_area status=draft opens_on closes_on
    response_target#0
feedback_responses private= no_register no_updated
  survey_id>@feedback_surveys token_hash submitted_on! channel=paper language=en
    issue_area overall# access#? communication#? respect#? would_recommend#? comment=
  index unique:idx_feedback_token(survey_id, token_hash) WHERE token_hash IS NOT NULL
  index idx_feedback_survey(survey_id, submitted_on)
retention_policies private= no_register
  record_type!u retain_months# action=review description= active#1
retention_items private= no_register
  record_type! entity_id# trigger_on! retain_until! status=retained legal_hold#0
    hold_reason= hold_placed_by>@staff? hold_placed_on hold_released_on archived_on
    destroyed_on destruction_method= approved_by>@staff? note=
  index idx_retention_due(status, retain_until)
  constraint UNIQUE (record_type, entity_id)
    """
)

TABLES_V5: tuple[Table, ...] = parse_tables(
    """
grant_payments private= no_register
  grant_id>@grants amount_cents# due_on! received_on reference= note=
  index idx_grant_payments(grant_id, due_on)
    """
)

MIGRATIONS_4_5: dict[int, list[str]] = {4: migrations(TABLES_V4), 5: migrations(TABLES_V5)}
