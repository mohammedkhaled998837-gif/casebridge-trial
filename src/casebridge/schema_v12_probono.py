"""Schema migration v12: pro bono panel, limitation diary, complaints, grant milestones.

Operations only. Pro bono placements coordinate external volunteers;
matching is an administrative shortlist, not an assessment of a case.
Limitation diary dates are entered by clinic staff from their own
records: Casebridge never calculates a limitation period or advises
whether a date is legally correct. Complaints track service handling
and learning actions. Grant milestones track funder deliverables."""

from .table_spec import Table, migrations, parse_tables

TABLES_V12: tuple[Table, ...] = parse_tables(
    """
probono_members private=normalized_name,exclusions,note
  full_name! normalized_name! firm= contact= issue_areas= languages=en capacity#2 status=active
    joined_on left_on exclusions= note=
  index idx_probono_members(status)
  constraint UNIQUE (normalized_name, firm)
probono_placements private=decline_reason,note
  member_id>@probono_members matter_id>@matters status=offered offered_on! responded_on
    completed_on hours_minutes#0 decline_reason= note=
  index idx_probono_placements(member_id, status)
  index idx_probono_placements_matter(matter_id, status)
limitation_entries private=source_note,close_note
  matter_id>@matters label! key_date! source_note= owner_staff_id>@staff? warning_days=90,30,7
    status=open supersedes_id>@limitation_entries? closed_on close_note=
  index idx_limitation_entries(status, key_date)
limitation_acknowledgements no_register
  entry_id>@limitation_entries staff_id>@staff? acknowledged_on! note=
  index idx_limitation_acks(entry_id, acknowledged_on)
complaints private=summary,ack_target_days,response_target_days,response_summary
  person_id>@persons? matter_id>@matters? category=service channel=in_person severity=medium
    summary! received_on! ack_target_days#5 response_target_days#28 acknowledged_on
    handler_staff_id>@staff? status=received responded_on response_summary= outcome= closed_on
  index idx_complaints(status, received_on)
complaint_actions private=evidence
  complaint_id>@complaints title! owner_staff_id>@staff? due_on status=open evidence= completed_on
  index idx_complaint_actions(status, due_on)
grant_milestones private=evidence_ref,submitted_by_staff_id,verified_by_staff_id,waive_reason,note
  grant_id>@grants title! kind=deliverable due_on owner_staff_id>@staff? weight#1
    depends_on_id>@grant_milestones? status=pending evidence_ref= submitted_by_staff_id>@staff?
    submitted_on verified_by_staff_id>@staff? verified_on waive_reason= note=
  index idx_grant_milestones(grant_id, status, due_on)
"""
)


MIGRATIONS_12: dict[int, list[str]] = {12: migrations(TABLES_V12)}
