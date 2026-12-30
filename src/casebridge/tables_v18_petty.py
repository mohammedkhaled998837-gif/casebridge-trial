"""Schema migration v18: petty cash, supplies, training, originals.

Operations only. Petty cash floats record small office cash held by a
named custodian; client money is never recorded here. Supplies track
consumables stock so reorder points are visible before the clinic runs
out. Training courses record external course bookings for staff; they
do not award CPD credit by themselves. The original-documents register
tracks clients' original documents held by the clinic (passports,
certificates) so every original can be returned and accounted for;
descriptions and storage locations never export as a CSV register.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below. The petty void day
(voided_on) is not declared here: it arrived at v48 as an ALTER, so
this v18 step stays as it was; its register and transfer columns are
declared explicitly beside those derivations.
"""

from .table_spec import Table, parse_tables

TABLES_V18: tuple[Table, ...] = parse_tables(
    """
petty_floats
  code!u premises_id>@premises? custodian_staff_id>@staff limit_cents#0 status=active opened_on!
    closed_on note=
  index idx_petty_floats(status, custodian_staff_id)
petty_transactions private=description,receipt_ref,void_reason,note
  float_id>@petty_floats kind=spend category=other amount_cents#0 occurred_on! staff_id>@staff?
    description= receipt_ref= status=recorded void_reason= note=
  index idx_petty_transactions(float_id, occurred_on)
petty_reconciliations private=resolution_note,note
  float_id>@petty_floats counted_on! counted_cents#0 expected_cents#0 variance_cents#0
    counter_staff_id>@staff status=balanced resolution_note= resolved_on note=
  index idx_petty_reconciliations(float_id, counted_on)
supply_items
  code!u name! category=stationery unit=each reorder_level#0 target_level#0 status=active note=
  index idx_supply_items(status, category)
supply_movements private=reason,reference,note
  item_id>@supply_items kind=receipt quantity#0 occurred_on! staff_id>@staff?
    premises_id>@premises? reason= reference= note=
  index idx_supply_movements(item_id, occurred_on)
supply_counts private=resolution_note,note
  item_id>@supply_items counted_on! counted_qty#0 expected_qty#0 variance_qty#0
    counter_staff_id>@staff status=balanced resolution_note= resolved_on note=
  index idx_supply_counts(item_id, counted_on)
training_courses private=location,note
  code!u title! provider= starts_on! ends_on! capacity#1 cost_cents#0 cpd_minutes#0 location=
    status=draft note=
  index idx_training_courses(status, starts_on)
course_bookings private=cancel_reason,note
  course_id>@training_courses staff_id>@staff status=booked booked_on! decided_on cancel_reason=
    note=
  index idx_course_bookings(course_id, status)
  index idx_course_bookings_staff(staff_id, status)
original_documents private=description,storage_location,returned_to,note
  reference!u matter_id>@matters? person_id>@persons? kind=other description= received_on!
    received_by_staff_id>@staff storage_location= due_return_on status=held returned_on
    returned_to= note=
  index idx_original_documents(status, due_return_on)
  index idx_original_documents_matter(matter_id, status)
document_custody_events private=location,note
  document_id>@original_documents kind=received staff_id>@staff occurred_on! location=
    identity_checked#0 note=
  index idx_document_custody(document_id, occurred_on)
"""
)
