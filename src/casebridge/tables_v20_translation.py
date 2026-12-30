"""Schema migration v20: translation, archive, vehicle pool, adjustments.

Operations only. Written-translation jobs record documents sent out
for translation and checked on return; the register never holds the
document text. Archive boxes record sealed boxes held off site and
their retrieval; contents are described by class and file count,
never by client name. The vehicle pool records clinic vehicles,
bookings, odometer readings and defects so an unroadworthy vehicle
is not booked. Access adjustments record reasonable adjustments
agreed for a client or staff member and when they are reviewed;
the detail of an adjustment is private and never exports as a CSV
register, as are archive locations, destruction references, vehicle
registrations and defect descriptions.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V20: tuple[Table, ...] = parse_tables(
    """
translation_jobs private=cancel_reason,note
  code!u matter_id>@matters? person_id>@persons? requested_by_staff_id>@staff
    supplier_id>@suppliers? source_language! target_language! document_kind=letter word_count#0
    quoted_cost_cents#0 actual_cost_cents#0 due_on! status=requested delivered_on
    checked_by_staff_id>@staff? checked_on cancel_reason= note=
  index idx_translation_jobs(status, due_on)
archive_boxes private=location_detail,destruction_ref,note
  code!u supplier_id>@suppliers? contents_class=closed_matters file_count#0 sealed_on!
    retention_review_on! legal_hold#0 status=stored location_detail= destroyed_on destruction_ref=
    note=
  index idx_archive_boxes(status, retention_review_on)
archive_retrievals
  box_id>@archive_boxes requested_by_staff_id>@staff requested_on! due_back_on! status=requested
    received_on returned_on note=
  index idx_archive_retrievals(box_id, status)
pool_vehicles private=registration,note
  code!u registration= make_model= seats#5 fuel_kind=petrol odometer_km#0 service_due_on
    inspection_due_on insurance_due_on status=active note=
  index idx_pool_vehicles(status)
vehicle_bookings private=cancel_reason,note
  vehicle_id>@pool_vehicles driver_staff_id>@staff purpose_kind=outreach starts_at! ends_at!
    status=booked start_odometer_km#? end_odometer_km#? fuel_added_ml#0 cancel_reason= note=
  index idx_vehicle_bookings(vehicle_id, status, starts_at)
vehicle_defects private=description,resolution_note
  vehicle_id>@pool_vehicles reported_by_staff_id>@staff severity=minor description= reported_on!
    status=open resolved_on resolution_note=
  index idx_vehicle_defects(vehicle_id, status)
access_adjustments private=detail,note
  person_id>@persons? staff_id>@staff? kind=communication detail= requested_on! status=requested
    agreed_on review_on ended_on note=
  index idx_access_adjustments(status, review_on)
adjustment_reviews
  adjustment_id>@access_adjustments reviewed_by_staff_id>@staff reviewed_on! outcome=continue
    next_review_on note=
  index idx_adjustment_reviews(adjustment_id, reviewed_on)
"""
)
