"""Schema migration v23: PAT testing, reminders, parking, library.

Operations only. PAT appliances record portable-appliance tests so a
failed or overdue appliance is visible, never assumed safe.
Appointment reminders record that a reminder was scheduled and what
happened when it was attempted; contact and message detail never
export. Parking bays and permits record who may use which bay and
when; holder names and vehicle registrations never export. Library
items and loans derive availability from copies minus outstanding
loans; shelf detail never exports.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V23: tuple[Table, ...] = parse_tables(
    """
pat_appliances private=location_detail,note
  code!u kind=other premises_id>@premises? location_detail= status=in_service
    test_interval_days#365 last_tested_on note=
  index idx_pat_appliances(status, kind)
pat_tests private=fault_detail,note
  appliance_id>@pat_appliances tested_by_staff_id>@staff tested_on! outcome=pass fault_detail=
    remedied#0 note=
  index idx_pat_tests(appliance_id, tested_on)
appointment_reminders private=contact_detail,message_detail,note
  appointment_id>@appointments person_id>@persons channel=sms language=en scheduled_on!
    status=scheduled consent_basis=explicit contact_detail= message_detail= sent_on confirmed_on
    note=
  index idx_reminders(status, scheduled_on)
reminder_attempts private=detail
  reminder_id>@appointment_reminders attempted_by_staff_id>@staff attempted_on! outcome=delivered
    detail=
  index idx_reminder_attempts(reminder_id, attempted_on)
parking_bays private=location_detail,note
  code!u premises_id>@premises? kind=standard status=active location_detail= note=
  index idx_parking_bays(status, kind)
parking_permits private=holder_name,vehicle_reg,revoke_reason,note
  bay_id>@parking_bays holder_kind=staff staff_id>@staff? holder_name= vehicle_reg= starts_on!
    ends_on! status=active revoked_on revoke_reason= note=
  index idx_parking_permits(bay_id, status, starts_on)
library_items private=shelf_detail,note
  code!u title! kind=book copies_total#1 loan_days#14 status=active shelf_detail= note=
  index idx_library_items(status, kind)
library_loans
  item_id>@library_items staff_id>@staff loaned_on! due_on! returned_on condition=
    status=outstanding lost_on note=
  index idx_library_loans(item_id, status, due_on)
"""
)
