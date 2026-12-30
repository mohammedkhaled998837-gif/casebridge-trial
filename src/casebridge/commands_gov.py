"""Governance command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import governance, outreach, qa, safeguarding
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (outreach, """
        outreach-location-add: add an outreach venue | keep kind
        | defaults kind=community_venue;address=;area=;contact_name=;contact=;capacity=0;note=
        outreach-location-list: list outreach venues
        outreach-location-show=get_location: show a venue with visit stats
        outreach-location-update: update venue capacity/contact/accessibility
        | boolean_optional step_free,hearing_loop
        outreach-location-deactivate: retire a venue with no open visits
        outreach-visit-schedule: schedule a mobile-clinic visit
        | defaults vehicle=;travel_minutes=0;expected_attendance=0;equipment=;note=
        outreach-visit-series=schedule_visit_series: schedule a regular mobile-clinic rota
        | keep interval_days
        | defaults interval_days=7;vehicle=;travel_minutes=0;expected_attendance=0;equipment=
        outreach-visit-list: list mobile-clinic visits
        outreach-visit-transition: confirm/complete/cancel a visit | defaults reason=
        | option_names to_status>to
        report-outreach: outreach coverage, upcoming and overdue visits
        """),
    (qa, """
        qa-review-schedule: schedule an independent case-file review | keep review_type
        | defaults review_type=file_review | option_names review_type>type
        qa-review-list: list QA reviews
        qa-review-show=get_review: show a QA review with checklist and actions
        qa-review-item=record_item: record a checklist item result | defaults note=
        | option_names item_key>item
        qa-review-item-add=add_custom_item: add a clinic-specific checklist item
        | option_names item_key>item
        qa-action-add: add a corrective action to a review
        qa-action-complete: complete a corrective action | defaults note=
        qa-review-complete: finish scoring a QA review | defaults summary=
        qa-review-close: close a review with no open actions
        qa-review-sample=schedule_sample: schedule reviews for oldest unreviewed open matters
        | rename issue>issue_area | keep limit,review_type
        | defaults limit=10;review_type=file_review | option_names review_type>type
        report-qa: QA pass rate, overdue reviews/actions, unreviewed matters
        """),
    (safeguarding, """
        safeguarding-log=log_incident: log a safeguarding incident (restricted)
        | keep severity,due_on | required severity,due_on
        | help_text severity=clinic's own severity grading, never assumed
        | help_text due_on=clinic's own response due date, never invented
        | defaults immediate_action=
        safeguarding-show=get_incident: show an incident (authorised staff only, audited)
        safeguarding-list=list_incidents: list incidents (authorised staff only, audited)
        safeguarding-transition=transition_incident: triage/investigate/close an incident
        | defaults outcome=;note= | option_names to_status>to
        safeguarding-assign=assign_incident: reassign an open incident to an authorised owner
        safeguarding-escalations=escalations: urgent open incidents, routing fields only
        report-safeguarding: aggregate safeguarding counts (no summaries)
        """),
    (governance, """
        board-member-add: add a board member | keep role | defaults role=trustee;contact=;note=
        board-member-list: list board members with term flags
        board-member-retire: retire a board member
        board-member-update: update a board member term/contact
        governance-meeting-schedule: schedule a board/committee meeting | keep kind,quorum_required
        | defaults kind=board;location=;quorum_required=1 | option_names quorum_required>quorum
        governance-meeting-series=schedule_series: schedule a recurring meeting calendar
        | keep interval_months,kind,quorum_required
        | defaults interval_months=3;kind=board;location=;quorum_required=1
        | option_names quorum_required>quorum
        governance-meeting-show=get_meeting: show a meeting with attendance/decisions
        governance-attendance=record_attendance: record attendance/conflict declaration
        | keep attendance | defaults attendance=present;conflict_note=
        governance-meeting-transition: mark a meeting held (quorate) or cancelled
        | defaults reason= | option_names to_status>to
        governance-decision-add=record_decision: record a decision from a held meeting
        | keep category,status | defaults decision=;category=operations;status=approved
        governance-decision-implement: mark a decision implemented | defaults note=
        governance-decision-list: decisions register
        governance-meeting-list: list meetings with quorum/decision counts
        governance-decision-defer: defer an approved decision | defaults note=
        report-governance: board terms, meetings, overdue decisions, minutes
        """),
)
# fmt: on
