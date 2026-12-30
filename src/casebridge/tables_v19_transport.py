"""Schema migration v19: transport, lone working, agency interpreters, waste.

Operations only. Transport voucher batches record prepaid travel
assistance the clinic issues to clients so they can attend; they are
not client money and carry no eligibility decision. Lone-working
sessions record where staff expect to be and when they expect to be
back so an overdue return is escalated, never tracked live. Agency
interpreter bookings record external interpreting bought in when the
internal panel cannot cover a language or mode. Confidential-waste
bins and collections record secure destruction of paper waste with a
witness and certificate reference. Private fields (voucher reasons,
lone-work locations, agency contacts, interpreter names, bin
locations, certificate references) never export as CSV registers.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V19: tuple[Table, ...] = parse_tables(
    """
transport_batches
  code!u mode=bus face_value_cents#0 quantity#0 supplier_id>@suppliers? purchased_on! expires_on
    status=active note=
  index idx_transport_batches(status, mode)
transport_vouchers private=reason,note
  batch_id>@transport_batches person_id>@persons matter_id>@matters? issued_by_staff_id>@staff
    issued_on! expires_on status=issued resolved_on reason= note=
  index idx_transport_vouchers(batch_id, status)
  index idx_transport_vouchers_person(person_id, status)
lone_work_sessions private=location_detail,cancel_reason,note
  staff_id>@staff buddy_staff_id>@staff kind=outreach location_detail= starts_at!
    expected_back_at! status=planned escalated_at completed_at cancel_reason= note=
  index idx_lone_work_sessions(status, expected_back_at)
  index idx_lone_work_staff(staff_id, status)
lone_work_checkins
  session_id>@lone_work_sessions staff_id>@staff kind=check_in occurred_at! expected_back_at note=
  index idx_lone_work_checkins(session_id, occurred_at)
interpreter_agencies private=contact,note
  code!u name! contact= languages= modes= hourly_rate_cents#0 status=active note=
  index idx_interpreter_agencies(status)
agency_interpreter_bookings private=interpreter_name,confirmation_ref,cancel_reason,note
  agency_id>@interpreter_agencies language! mode=in_person matter_id>@matters? person_id>@persons?
    requested_by_staff_id>@staff starts_at! ends_at! interpreter_name= confirmation_ref=
    cost_cents#0 status=requested cancel_reason= note=
  index idx_agency_bookings(status, starts_at)
  index idx_agency_bookings_agency(agency_id, status)
waste_bins private=location_detail,note
  code!u premises_id>@premises? location_detail= capacity_litres#0 fill_percent#0 status=active
    last_emptied_on note=
  index idx_waste_bins(status, fill_percent)
waste_collections private=certificate_ref,note
  bin_id>@waste_bins supplier_id>@suppliers? scheduled_on! status=scheduled collected_on
    certificate_ref= weight_grams#0 witnessed_by_staff_id>@staff? note=
  index idx_waste_collections(bin_id, status)
  index idx_waste_collections_due(status, scheduled_on)
"""
)
