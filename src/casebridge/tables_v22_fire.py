"""Schema migration v22: fire safety, cleaning, helpdesk, PPE.

Operations only. Fire equipment and drills record checks so a
failed extinguisher or overdue drill is visible, never assumed.
Cleaning schedules and visits record whether contracted cleaning
actually happened and its quality; cleaner names and issue detail
never export. Helpdesk tickets record internal IT requests with a
priority-derived due date; subject, detail and updates never export
or appear in reports. PPE stock is derived from issues and returns
so available quantity is never typed in; storage location never
exports.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V22: tuple[Table, ...] = parse_tables(
    """
fire_equipment private=location_detail,note
  code!u kind=extinguisher premises_id>@premises? location_detail= status=in_service installed_on
    service_due_on check_interval_days#30 last_checked_on note=
  index idx_fire_equipment(status, kind)
fire_checks private=fault_detail,note
  equipment_id>@fire_equipment checked_by_staff_id>@staff checked_on! outcome=pass fault_detail=
    remedied#0 note=
  index idx_fire_checks(equipment_id, checked_on)
fire_drills private=issues,note
  premises_id>@premises? conducted_by_staff_id>@staff held_on! evacuation_seconds#0 participants#0
    outcome=satisfactory issues= follow_up_due_on status=open closed_on closed_by_staff_id>@staff?
    note=
  index idx_fire_drills(status, held_on)
cleaning_schedules private=areas,note
  code!u premises_id>@premises? supplier_id>@suppliers? frequency=weekly weekday#? areas=
    expected_minutes#60 starts_on! ends_on status=active note=
  index idx_cleaning_schedules(status, frequency)
cleaning_visits private=cleaner_name,issue_detail,note
  schedule_id>@cleaning_schedules scheduled_on! cleaner_name= status=scheduled completed_on
    actual_minutes#? quality=not_checked issue_detail= note=
  index idx_cleaning_visits(status, scheduled_on)
  constraint UNIQUE(schedule_id, scheduled_on)
cleaning_issues private=detail,resolution
  premises_id>@premises? schedule_id>@cleaning_schedules? reported_by_staff_id>@staff reported_on!
    category=missed_area severity=low detail= status=open resolved_on resolved_by_staff_id>@staff?
    resolution=
  index idx_cleaning_issues(status, severity)
helpdesk_tickets private=subject,detail,resolution
  code!u reported_by_staff_id>@staff assignee_staff_id>@staff? it_system_id>@it_systems?
    category=software priority=normal subject! detail= status=open opened_on! due_on! resolved_on
    resolution= closed_on
  index idx_helpdesk_tickets(status, due_on)
helpdesk_updates private=body
  ticket_id>@helpdesk_tickets author_staff_id>@staff kind=comment body! created_on!
  index idx_helpdesk_updates(ticket_id, created_on)
ppe_items private=location_detail,note
  code!u kind=gloves size= stock_quantity#0 reorder_level#0 expiry_on location_detail=
    status=active note=
  index idx_ppe_items(status, kind)
ppe_issues
  item_id>@ppe_items staff_id>@staff issued_on! quantity# returned_quantity#0 returned_on
    condition= note=
  index idx_ppe_issues(item_id, staff_id)
"""
)
