"""Schema migration v10: equality, language access, supervision, funder packs.

Operations only. Equality profiles exist solely to produce
consent-based aggregates with small-cell suppression; they never
feed intake, eligibility, or matter decisions. Language access
planning matches recorded demand to provisions and translated
materials. Casework supervision records staff support arrangements,
sessions, and follow-up actions. Funder reporting packs assemble
requirements, verified figures, and post-submission queries per
grant."""

from .table_spec import Table, migrations, parse_tables

TABLES_V10: tuple[Table, ...] = parse_tables(
    """
equality_profiles private= no_register
  person_id>@persons!u consent_status=not_asked consent_on age_band=unknown gender=unknown
    ethnicity=unknown disability=unknown religion=unknown sexual_orientation=unknown
    caring_responsibility=unknown
  index idx_equality_profiles(consent_status)
equality_benchmarks private= no_register
  dimension! category! population_share_bp# source= effective_on
  constraint UNIQUE (dimension, category)
equality_actions private=evidence,completed_on
  dimension! category= title! owner_staff_id>@staff? due_on status=open evidence= completed_on
  index idx_equality_actions(status, due_on)
language_access_plans private= no_register
  title! period_start! period_end! owner_staff_id>@staff? status=draft target_coverage_bp#9000
    review_note=
  index idx_language_plans(status, period_start)
language_provisions private=
  plan_id>@language_access_plans language! channel=interpreter provider= capacity_sessions#0
    status=planned review_on cost_cents#0
  index idx_language_provisions(plan_id, language, status)
  constraint UNIQUE (plan_id, language, channel)
language_materials private=
  title! language! format=leaflet version=1 status=draft reviewed_on review_due_on
  index idx_language_materials(language, status, review_due_on)
  constraint UNIQUE (title, language, version)
language_requests no_register
  language! context=intake requested_on! fulfilled_on status=open intake_id>@intakes? note=
  index idx_language_requests(language, status, requested_on)
supervision_arrangements private=focus
  supervisee_staff_id>@staff supervisor_staff_id>@staff cadence_days#30 focus= status=active
    starts_on! ends_on
  index idx_supervision_arr(status, supervisee_staff_id)
supervision_sessions private= no_register
  arrangement_id>@supervision_arrangements scheduled_on! held_on status=scheduled mode=in_person
    duration_minutes#? matters_reviewed#0 wellbeing_discussed#0 summary= cancel_reason=
  index idx_supervision_sessions(arrangement_id, status)
  constraint UNIQUE (arrangement_id, scheduled_on)
supervision_actions private=evidence
  session_id>@supervision_sessions title! owner_staff_id>@staff? due_on status=open evidence=
    completed_on
  index idx_supervision_actions(status, due_on)
funder_report_packs private=prepared_by_staff_id,submitted_ref,feedback entity=funder_packs
  grant_id>@grants title! period_start! period_end! due_on status=draft
    prepared_by_staff_id>@staff? submitted_on submitted_ref= submission_count#0 accepted_on
    feedback=
  index idx_funder_packs(grant_id, status, due_on)
funder_report_requirements private= no_register
  pack_id>@funder_report_packs kind=narrative title! required#1 status=pending evidence_ref=
    waived_reason=
  constraint UNIQUE (pack_id, kind, title)
funder_report_figures private= entity=funder_figures
  pack_id>@funder_report_packs key! label! value#0 unit=count source=manual
    verified_by_staff_id>@staff? verified_on
  constraint UNIQUE (pack_id, key)
funder_report_queries private=response entity=funder_queries
    csv_order=id,pack_id,question,raised_on,due_on,status,responded_on
  pack_id>@funder_report_packs question! raised_on! due_on response= responded_on status=open
  index idx_funder_queries(pack_id, status, due_on)
"""
)


MIGRATIONS_10: dict[int, list[str]] = {10: migrations(TABLES_V10)}
