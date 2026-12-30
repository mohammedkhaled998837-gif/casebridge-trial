"""Schema migration v11: education, pathways, journeys, accreditation.

Operations only. Community legal education records general-information
sessions and attendance; it never records advice given to an individual.
Referral pathways map the agreed operational route from entry point to
partner service. Client journey mapping records touchpoints, waits and
friction so service design can be improved. Accreditation readiness
tracks standards, evidence, verification and corrective actions."""

from .table_spec import Table, migrations, parse_tables

TABLES_V11: tuple[Table, ...] = parse_tables(
    """
education_modules private=learning_outcomes,materials_ref
  title! topic=other audience=general_public learning_outcomes= materials_ref= version=1
    status=draft reviewed_on review_due_on
  index idx_education_modules(status, review_due_on)
  constraint UNIQUE (title, version)
education_sessions private=location_id,location_text,facilitator_staff_id,partner_id,
    series_key,delivered_on,accessibility_notes,cancel_reason
  title! module_id>@education_modules? topic=other audience=general_public language=en
    mode=in_person location_id>@outreach_locations? location_text= facilitator_staff_id>@staff?
    partner_id>@partners? starts_at! ends_at! capacity#20 status=planned series_key= delivered_on
    actual_attendance#? accessibility_notes= cancel_reason=
  index idx_education_sessions(status, starts_at)
education_registrations no_register
  session_id>@education_sessions person_id>@persons? display_name= contact_channel=
    status=registered registered_on! confidence_before#? confidence_after#? satisfaction#?
    follow_up_needed#0 note=
  index idx_education_regs(session_id, status)
referral_pathways private=description entity=pathways
  name!u issue_area=other entry_point=intake description= status=draft owner_staff_id>@staff?
    target_days#30 review_on last_reviewed_on
  index idx_pathways(status, issue_area, review_on)
referral_pathway_steps private= no_register
  pathway_id>@referral_pathways position# step_kind=refer title! partner_id>@partners?
    responsible=clinic expected_days#0 eligibility_note= handoff_method= required_documents=
  constraint UNIQUE (pathway_id, position)
pathway_uses private=outcome,deviation_reason
  pathway_id>@referral_pathways referral_id>@referrals?u intake_id>@intakes? started_on!
    completed_on status=in_progress current_step_position#1 outcome= deviation_reason=
  index idx_pathway_uses(pathway_id, status)
journey_maps private=last_reviewed_on
  name!u persona= issue_area=other status=draft owner_staff_id>@staff? review_on last_reviewed_on
  index idx_journey_maps(status, review_on)
journey_stages private= no_register
  map_id>@journey_maps position# name! channel=in_person target_days#0 owner_role=
    success_criteria= friction_risks=
  constraint UNIQUE (map_id, position)
  constraint UNIQUE (map_id, name)
journey_touchpoints no_register
  person_id>@persons intake_id>@intakes? matter_id>@matters? stage_id>@journey_stages? stage_name=
    channel=in_person occurred_on! wait_days#0 friction_score#? outcome= note=
  index idx_journey_touch(person_id, occurred_on)
journey_pain_points private=resolution,evidence entity=pain_points
  map_id>@journey_maps stage_id>@journey_stages? title! severity=medium evidence_count#1
    status=open owner_staff_id>@staff? due_on resolution= evidence=
  index idx_journey_pain(status, due_on)
accreditation_frameworks private= no_register
  name! body= version=1 status=draft valid_from valid_until description=
  constraint UNIQUE (name, version)
accreditation_criteria private= no_register
  framework_id>@accreditation_frameworks code! title! category=governance mandatory#0 weight#1
    evidence_guidance=
  constraint UNIQUE (framework_id, code)
accreditation_cycles private=decision_note
  framework_id>@accreditation_frameworks title! status=preparing lead_staff_id>@staff? target_on
    submitted_on decision_on expires_on decision_note=
  index idx_accred_cycles(status, target_on)
accreditation_assessments no_register
  cycle_id>@accreditation_cycles criterion_id>@accreditation_criteria result=pending evidence_ref=
    assessed_by_staff_id>@staff? assessed_on verified_by_staff_id>@staff? verified_on note=
  constraint UNIQUE (cycle_id, criterion_id)
accreditation_actions private=evidence
  cycle_id>@accreditation_cycles assessment_id>@accreditation_assessments? title!
    owner_staff_id>@staff? due_on status=open evidence= completed_on
  index idx_accred_actions(status, due_on)
accreditation_visits private= no_register
  cycle_id>@accreditation_cycles visit_on! assessor_name= mode=in_person status=scheduled outcome=
    report_ref=
"""
)


MIGRATIONS_11: dict[int, list[str]] = {11: migrations(TABLES_V11)}
