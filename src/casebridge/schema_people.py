"""Schema migration v8: impact, wellbeing, interpreter QA, partnerships.

Operations only: impact records describe service outcomes in
aggregate, wellbeing check-ins support staff (never performance
management), interpreter QA records credentials and observed
practice, and memoranda record joint working with partners.
"""

from .table_spec import Table, migrations, parse_tables

TABLES_V8: tuple[Table, ...] = parse_tables(
    """
impact_outcomes private= no_register
  title! level=short parent_id>@impact_outcomes? objective_id>@strategic_objectives?
    description= status=active
  index idx_impact_outcomes(status, level)
impact_indicators private= no_register
  outcome_id>@impact_outcomes name! unit=percent direction=higher baseline_value%
    target_value%! method= frequency=quarterly active#1
impact_measurements private= no_register no_updated
  indicator_id>@impact_indicators period_start! period_end! value%! sample_size#0
    note=
  index idx_impact_meas(indicator_id, period_end)
  constraint UNIQUE (indicator_id, period_start, period_end)
impact_evidence private= no_register no_updated
  outcome_id>@impact_outcomes kind=survey title! source= period_start period_end
    strength=moderate summary=
wellbeing_checkins private= no_register no_updated
  staff_id>@staff checked_on! energy# workload# support# note=
  index idx_wellbeing(checked_on, staff_id)
  constraint UNIQUE (staff_id, checked_on)
caseload_reviews private= no_register
  reviewed_on! reviewer_staff_id>@staff? status=open note=
caseload_actions private= no_register
  review_id>@caseload_reviews matter_id>@matters from_staff_id>@staff?
    to_staff_id>@staff reason= status=proposed completed_on
  index idx_caseload_actions(review_id, status)
interpreter_credentials private= no_register
  interpreter_id>@interpreters kind=qualification reference= issued_on expires_on
    verified_on active#1
  index idx_interp_cred(interpreter_id, expires_on)
interpreter_reviews private= no_register no_updated
  interpreter_id>@interpreters reviewed_on! reviewer_staff_id>@staff? accuracy#
    terminology# conduct# result=pass note=
interpreter_feedback private= no_register
  interpreter_id>@interpreters received_on! category=quality severity=low status=open
    resolved_on resolution=
partnership_mous private= no_register
  partner_id>@partners title! status=draft starts_on ends_on signed_on review_on
    scope=
  index idx_mous(partner_id, status, ends_on)
mou_commitments private= no_register
  mou_id>@partnership_mous side=joint title! owner_staff_id>@staff? due_on status=open
    completed_on evidence_note=
joint_protocols private= no_register
  mou_id>@partnership_mous title! area=referral steps= response_days#5 version#1
    review_on active#1
    """
)

MIGRATIONS_8: dict[int, list[str]] = {8: migrations(TABLES_V8)}
