"""Schema migration v9: involvement, recruitment, records, annual report.

Operations only: involvement panels record how service users shape
the service (never their cases), recruitment deepens the volunteer
pipeline with campaigns/interviews/checks, records adds schedule
reviews and witnessed destruction batches with an immutable log on
top of the existing retention items, and the annual report pack
assembles sections and verified figures for publication."""

from .table_spec import Table, migrations, parse_tables

TABLES_V9: tuple[Table, ...] = parse_tables(
    """
involvement_panels private=accessibility_notes entity=panels
  name! focus=other status=forming facilitator_staff_id>@staff? cadence_days#90 target_members#8
    accessibility_notes= starts_on ends_on
  index idx_panels(status, focus)
panel_members private=accessibility_needs
  panel_id>@involvement_panels person_id>@persons? display_name! role=member status=invited
    joined_on left_on consent_to_contact#0 accessibility_needs= expenses_eligible#1
  index idx_panel_members(panel_id, status)
panel_meetings private= no_register
  panel_id>@involvement_panels scheduled_on! mode=in_person location= status=scheduled held_on
    agenda= notes=
  index idx_panel_meetings(panel_id, scheduled_on)
panel_attendance private= no_register no_updated
  meeting_id>@panel_meetings member_id>@panel_members attended#0 apologies#0
  constraint UNIQUE (meeting_id, member_id)
panel_recommendations private=response entity=recommendations
  panel_id>@involvement_panels meeting_id>@panel_meetings? title! category=service status=proposed
    proposed_on! owner_staff_id>@staff? due_on response= decided_on implemented_on
  index idx_panel_recs(panel_id, status, due_on)
panel_expenses private= no_register
  member_id>@panel_members meeting_id>@panel_meetings? kind=travel amount_cents# claimed_on!
    receipt_ref= status=submitted decided_on paid_on
recruitment_campaigns private= entity=campaigns
  title! role_title= issue_area=other channel=community target_recruits#1 status=draft starts_on
    ends_on owner_staff_id>@staff?
  index idx_campaigns(status, ends_on)
recruitment_applications entity=applications
  campaign_id>@recruitment_campaigns volunteer_id>@volunteers stage=applied applied_on!
    stage_changed_on! source= note=
  index idx_recruit_apps(campaign_id, stage)
  constraint UNIQUE (campaign_id, volunteer_id)
volunteer_interviews no_register
  application_id>@recruitment_applications interviewer_staff_id>@staff? scheduled_on!
    mode=in_person status=scheduled motivation#? availability#? communication#? outcome= note=
volunteer_checks private=reference entity=checks
  volunteer_id>@volunteers kind=reference status=requested requested_on! due_on received_on
    expires_on verified_by_staff_id>@staff? reference=
  index idx_vol_checks(volunteer_id, kind, status)
recruitment_events private= no_register
  campaign_id>@recruitment_campaigns? title! held_on! venue= capacity#0 registrations#0
    attendees#0 status=planned
schedule_reviews no_register
  reviewed_on! reviewer_staff_id>@staff? status=open next_review_on completed_on note=
schedule_policy_reviews private= no_register no_updated
  review_id>@schedule_reviews record_type! decision=keep rationale= new_retain_months#?
    new_action=
  constraint UNIQUE (review_id, record_type)
destruction_batches private= no_register
  title! scheduled_on! method= status=planned approved_by_staff_id>@staff? approved_on
    witness_staff_id>@staff? completed_on certificate_ref=
  index idx_destruction_batches(status, scheduled_on)
destruction_batch_items private= no_register no_updated
  batch_id>@destruction_batches retention_item_id>@retention_items status=pending
    exclusion_reason=
  constraint UNIQUE (batch_id, retention_item_id)
destruction_log private= no_updated
  batch_id>@destruction_batches? retention_item_id>@retention_items record_type! entity_id#
    destroyed_on! method= approved_by_staff_id>@staff? witness_staff_id>@staff? certificate_ref=
  index idx_destruction_log(destroyed_on, record_type)
  constraint UNIQUE (retention_item_id)
annual_reports private= no_register
  year#u title! period_start! period_end! status=draft summary= prepared_by_staff_id>@staff?
    approved_by_board_member_id>@board_members? approved_on published_on publication_target_on
annual_report_sections private= no_register
  report_id>@annual_reports kind! title! body= status=draft author_staff_id>@staff?
  constraint UNIQUE (report_id, kind)
annual_report_figures private= entity=annual_figures
  report_id>@annual_reports key! label! value#0 source=manual verified_by_staff_id>@staff?
    verified_on
  constraint UNIQUE (report_id, key)
"""
)


MIGRATIONS_9: dict[int, list[str]] = {9: migrations(TABLES_V9)}
