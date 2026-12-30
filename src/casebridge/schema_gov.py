"""Schema migration v6: outreach, QA reviews, safeguarding, governance.

Administrative records only. Safeguarding rows hold the minimum
operational detail needed to route and close an incident; access is
restricted in the service layer, and aggregate reporting never
exposes summaries.
"""

from .table_spec import Table, migrations, parse_tables

TABLES_V6: tuple[Table, ...] = parse_tables(
    """
outreach_locations private= no_register
  name! normalized_name!u kind=community_venue address= area= contact_name= contact=
    capacity#0 step_free#0 hearing_loop#0 partner_id>@partners? active#1 note=
  index idx_outreach_locations_area(active, area)
outreach_visits private= no_register
  location_id>@outreach_locations session_id>@clinic_sessions? title! starts_at!
    ends_at! status=planned lead_staff_id>@staff? driver_staff_id>@staff? vehicle=
    travel_minutes#0 expected_attendance#0 actual_attendance#? mileage_km#? equipment=
    cancel_reason= note=
  index idx_outreach_visits_time(status, starts_at)
  index idx_outreach_visits_location(location_id, starts_at)
qa_reviews private= no_register
  matter_id>@matters reviewer_id>@staff review_type=file_review status=scheduled
    scheduled_on! started_on completed_on overall= summary=
  index idx_qa_reviews_status(status, scheduled_on)
  index idx_qa_reviews_matter(matter_id, scheduled_on)
qa_review_items private= no_register
  review_id>@qa_reviews item_key! label! result=pending note=
  constraint UNIQUE (review_id, item_key)
qa_actions private= no_register
  review_id>@qa_reviews description! owner_id>@staff due_on! status=open completed_on
    completion_note=
  index idx_qa_actions_due(status, due_on)
safeguarding_incidents private= no_register
  reference!u category! severity=medium status=reported reported_on!
    reported_by>@staff assigned_to>@staff? matter_id>@matters?
    location_id>@outreach_locations? session_id>@clinic_sessions? summary!
    immediate_action= due_on external_referral#0 external_referral_on closed_on
    outcome=
  index idx_safeguarding_status(status, severity, due_on)
board_members private= no_register
  full_name! normalized_name! role=trustee appointed_on! term_ends_on active#1
    contact= note=
  index idx_board_members_active(active, role)
governance_meetings private= no_register
  title! kind=board starts_at! ends_at! location= status=scheduled quorum_required#1
    minutes_status=pending cancel_reason=
  index idx_governance_meetings_time(status, starts_at)
meeting_attendance private= no_register
  meeting_id>@governance_meetings board_member_id>@board_members attendance=present
    conflict_declared#0 conflict_note=
  constraint UNIQUE (meeting_id, board_member_id)
governance_decisions private= no_register
  meeting_id>@governance_meetings title! decision= category=operations status=approved
    owner_staff_id>@staff? owner_board_member_id>@board_members? due_on implemented_on
    implementation_note=
  index idx_governance_decisions_due(status, due_on)
    """
)

MIGRATIONS_6: dict[int, list[str]] = {6: migrations(TABLES_V6)}
