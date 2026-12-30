"""Schema migrations v1-v3 (foundation, waitlist, sessions)."""

from .table_spec import Table, migrations, parse_tables

TABLES_V1: tuple[Table, ...] = parse_tables(
    """
staff private= no_register no_updated
  name! role! languages! capacity# active#1
interpreters private= no_register no_updated
  name! languages! modes! active#1
persons private= no_register no_updated
  full_name! normalized_name! language! contact= household_size# monthly_income_cents#
  index idx_persons_normalized(normalized_name)
intakes private= no_register
  person_id>@persons issue_area! urgency! summary! status! received_on!
    screener_id>@staff? eligibility=unassessed eligibility_note=
    conflict_status=unchecked conflict_note= decision_reason=
adverse_parties private= no_register no_updated no_created
  intake_id>@intakes full_name! normalized_name!
  index idx_adverse_normalized(normalized_name)
matters private= no_register
  intake_id>@intakes!u person_id>@persons issue_area! title! status! priority!
    lead_staff_id>@staff? forum= reference= opened_on! closed_on close_reason=
deadlines private= no_register no_updated
  matter_id>@matters title! kind! due_on! owner_id>@staff? status=pending completed_on
    note=
  index idx_deadlines_due(status, due_on)
appointments private= no_register no_updated
  matter_id>@matters? intake_id>@intakes? person_id>@persons staff_id>@staff
    interpreter_id>@interpreters? starts_at! ends_at! mode! location= purpose!
    status=scheduled
  index idx_appointments_staff(staff_id, status, starts_at)
  constraint CHECK (matter_id IS NOT NULL OR intake_id IS NOT NULL)
documents private= no_register no_updated
  matter_id>@matters name! required#1 status=needed received_on verified_by>@staff?
    waive_reason=
  constraint UNIQUE (matter_id, name)
referrals private= no_register no_updated
  intake_id>@intakes? matter_id>@matters? organisation! reason! status=sent sent_on!
    follow_up_on outcome=
  constraint CHECK (intake_id IS NOT NULL OR matter_id IS NOT NULL)
audit_log private= no_register no_updated
  actor! action! entity! entity_id# detail=
    """
)

TABLES_V2: tuple[Table, ...] = parse_tables(
    """
waitlist_entries private= no_register
  intake_id>@intakes!u queue! status=waiting enqueued_on! offered_on offer_expires_on
    decision_reason=
  index idx_waitlist_queue(queue, status, enqueued_on)
deadline_rules private= no_register
  matter_id>@matters title! kind! owner_id>@staff? interval_days# anchor_on! end_on
    max_occurrences#? status=active
  index idx_deadline_rules_matter(matter_id, status)
    """
)

TABLES_V3: tuple[Table, ...] = parse_tables(
    """
clinic_sessions private= no_register
  title! issue_area mode=in_person location= starts_at! ends_at! capacity#
    status=scheduled
  index idx_sessions_time(status, starts_at)
session_staff private= no_register no_updated
  session_id>@clinic_sessions staff_id>@staff role=support
  constraint UNIQUE (session_id, staff_id)
session_interpreters private= no_register no_updated
  session_id>@clinic_sessions interpreter_id>@interpreters language!
  constraint UNIQUE (session_id, interpreter_id, language)
session_bookings private= no_register
  session_id>@clinic_sessions person_id>@persons intake_id>@intakes?
    matter_id>@matters? status=booked booked_on! waitlist_position#? outcome_note=
  index idx_session_bookings(session_id, status, id)
  index unique:idx_session_booking_active(session_id, person_id)
    WHERE status IN ('booked', 'waitlisted')
checklist_templates private= no_register
  name! normalized_name!u issue_area! description= active#1
checklist_template_items private= no_register no_updated
  template_id>@checklist_templates name! required#1 sort_order#0
  constraint UNIQUE (template_id, name)
    """
)

TABLES_V3_2: tuple[Table, ...] = parse_tables(
    """
partners private= no_register
  organisation! normalized_name!u contact= issue_areas= response_target_days#14
    active#1
    """
)

TABLES_V3_3: tuple[Table, ...] = parse_tables(
    """
referral_followups private= no_register no_updated
  referral_id>@referrals due_on! note= status=pending completed_on outcome=
  index idx_followups_due(status, due_on)
    """
)

MIGRATIONS_1_3: dict[int, list[str]] = {
    1: migrations(TABLES_V1),
    2: migrations(TABLES_V2)
    + ["ALTER TABLE deadlines ADD COLUMN rule_id INTEGER REFERENCES deadline_rules(id)"]
    + ["ALTER TABLE deadlines ADD COLUMN occurrence INTEGER"]
    + ["ALTER TABLE deadlines ADD COLUMN parent_deadline_id INTEGER REFERENCES deadlines(id)"]
    + [
        "CREATE UNIQUE INDEX idx_deadlines_rule_occurrence ON deadlines(rule_id, occurrence)"
        " WHERE rule_id IS NOT NULL"
    ],
    3: migrations(TABLES_V3)
    + [
        "ALTER TABLE documents ADD COLUMN template_item_id INTEGER"
        " REFERENCES checklist_template_items(id)"
    ]
    + migrations(TABLES_V3_2)
    + ["ALTER TABLE referrals ADD COLUMN partner_id INTEGER REFERENCES partners(id)"]
    + migrations(TABLES_V3_3)
    + ["ALTER TABLE matters ADD COLUMN outcome_code TEXT NOT NULL DEFAULT ''"]
    + ["ALTER TABLE matters ADD COLUMN outcome_recorded_on TEXT"],
}
