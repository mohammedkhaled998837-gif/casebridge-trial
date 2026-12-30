"""Schema migration v17: rooms, appraisals, travel claims, site keys.

Operations only. The room register records bookable rooms at clinic
premises and who booked them when; booking titles and notes can name
clients, so they never export as a CSV register. Appraisals record
that a staff review happened, its objectives and the reviewer's
recorded rating; Casebridge never scores anyone itself. Travel
claims record staff journeys and the mileage arithmetic the clinic
configured; they are not payroll. The site-key register tracks
physical keys, fobs and cards by label only — key codes, alarm
combinations and safe combinations are never stored.

Declared once via table_spec: schema DDL, CSV register columns and
transfer columns derive from TABLES below.
"""

from .table_spec import Table, parse_tables

TABLES_V17: tuple[Table, ...] = parse_tables(
    """
rooms
  premises_id>@premises code! name! capacity#2 step_free#0 hearing_loop#0 confidential#0
    status=active note=
  index idx_rooms(premises_id, status)
  constraint UNIQUE (premises_id, code)
room_bookings private=title,cancel_reason,note
  room_id>@rooms title! kind=client_meeting booked_by_staff_id>@staff matter_id>@matters?
    starts_at! ends_at! attendees#2 status=booked cancel_reason= note=
  index idx_room_bookings(room_id, starts_at)
  index idx_room_bookings_staff(booked_by_staff_id, starts_at)
appraisal_cycles
  code!u title! period_start! period_end! due_on! status=draft note=
  index idx_appraisal_cycles(status, due_on)
appraisals private=overall_rating,summary,note
  cycle_id>@appraisal_cycles staff_id>@staff reviewer_staff_id>@staff status=scheduled
    self_review_on held_on overall_rating= summary= note=
  index idx_appraisals(cycle_id, status)
  index idx_appraisals_staff(staff_id, status)
  constraint UNIQUE (cycle_id, staff_id)
appraisal_objectives private=measure,progress_note,sort_order
  appraisal_id>@appraisals title! measure= weight_pct#0 status=open progress_note= sort_order#0
  index idx_appraisal_objectives(appraisal_id, status)
travel_claims private=purpose,destination,decision_note,note
  reference!u staff_id>@staff matter_id>@matters? purpose! destination= travelled_on! mode=car
    distance_km#0 rate_cents_per_km#0 other_costs_cents#0 total_cents#0 status=draft submitted_on
    approver_staff_id>@staff? decided_on decision_note= paid_on note=
  index idx_travel_claims(status, travelled_on)
  index idx_travel_claims_staff(staff_id, travelled_on)
site_keys private=label,note
  code!u label! kind=key premises_id>@premises? status=available note=
  index idx_site_keys(status, premises_id)
key_issues
  key_id>@site_keys staff_id>@staff issued_on! due_back_on returned_on return_condition=
    status=issued note=
  index idx_key_issues(key_id, status)
  index idx_key_issues_staff(staff_id, status)
"""
)
