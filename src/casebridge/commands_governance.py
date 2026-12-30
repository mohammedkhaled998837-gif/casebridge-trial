"""Round-8 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import (
    annual_pack,
    annual_report,
    involvement,
    involvement_actions,
    records_log,
    records_schedule,
    recruitment,
    recruitment_checks,
    settings,
)
from .command_spec import ExtraArg, groups, override

# fmt: off
COMMANDS = groups(
    (involvement, """
        panel-create: create a service-user involvement panel
        panel-transition: activate/pause/close a panel
        panel-list: list involvement panels
        panel-member-add: invite a panel member
        | rename consent>consent_to_contact,no_expenses>expenses_eligible | negate expenses_eligible
        | defaults display_name=
        panel-member-transition: activate/pause/leave/re-invite a member
        | rename consent>consent_to_contact | defaults consent=None
        panel-member-list: list panel members
        panel-meeting-schedule: schedule a panel meeting
        panel-attendance=record_attendance: record meeting attendance or apologies
        | negate_any attended=absent+apologies | extra absent:flag+unused
        | order meeting_id,member_id,absent,apologies
        panel-meeting-transition: mark a meeting held (quorate) or cancelled
        panel-meeting-list: list panel meetings with quorum
        """),
    (involvement_actions, override(
            "panel-expense-claim", "claim panel participation expenses", "claim_expense",
            exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: involvement_actions.claim_expense(
                store, actor, member_id=args.member_id, amount_cents=args.amount_cents,
                kind=args.kind or "travel", meeting_id=args.meeting_id,
                claimed_on=args.claimed_on, receipt_ref=args.receipt_ref or "",
                choices=settings.load_user_choices(args.choices_file),
            ),
        )),
    (involvement_actions, """
        panel-recommendation-add: record a panel recommendation
        panel-recommendation-transition: accept/implement/reject a recommendation
        panel-recommendation-list: list recommendations with overdue flags
        panel-expense-transition: approve/reject/pay an expense claim
        panel-expense-list: list panel expense claims
        report-involvement: panels, attendance, recommendations, expenses
        | keep unanswered_target_days
        | help_text unanswered_target_days=clinic's own unanswered target in days
        """),
    (recruitment, """
        campaign-create: create a volunteer recruitment campaign
        campaign-transition: open/close/cancel a campaign
        campaign-list: list recruitment campaigns
        application-add: add a volunteer application to a campaign
        application-transition: move an application through the funnel
        application-list: list applications with stale flags | keep stale_target_days
        | help_text stale_target_days=clinic's own stale target in days; omitted means not assessed
        interview-schedule: schedule a volunteer interview
        interview-complete: complete an interview with scores and outcome
        interview-transition: mark an interview no-show or cancelled
        interview-list: list volunteer interviews
        """),
    (recruitment_checks, """
        check-request: request a volunteer reference/identity check
        check-transition: receive/verify/fail a volunteer check
        check-expire: sweep verified checks past expiry
        check-list: list volunteer checks with overdue flags
        recruitment-event-create: plan a recruitment info event
        recruitment-event-complete: record event registrations and attendance
        recruitment-event-cancel: cancel a planned recruitment event
        recruitment-event-list: list recruitment events
        report-recruitment: funnel, stale applications, checks, sources
        | keep stale_target_days
        | help_text stale_target_days=clinic's own stale target in days
        """),
    (records_schedule, """
        schedule-review-start: start a retention schedule review
        schedule-review-decision=record_policy_decision: record keep/amend/retire for a policy
        schedule-review-complete: complete review, applying decisions
        schedule-review-list: list retention schedule reviews
        destruction-batch-create: plan a destruction batch
        destruction-batch-add-item=add_batch_item: add a due retention item to a batch
        destruction-batch-exclude-item=exclude_batch_item: exclude a batch item with a reason
        destruction-batch-approve: approve a destruction batch
        destruction-batch-complete: destroy batch items with a witness
        destruction-batch-cancel: cancel a planned/approved batch
        destruction-batch-list: list destruction batches
        """),
    (records_log, """
        destruction-log-list: list the immutable destruction log
        destruction-log-backfill: log items destroyed before batches existed
        destruction-certificate-verify: re-verify a batch certificate
        retention-forecast: retention items falling due by month
        report-records: schedule review, batches, log and forecast
        """),
    (annual_report, """
        annual-create=create_report: create an annual report
        annual-summary=update_summary: set the annual report summary
        annual-transition=transition_report: review/approve/publish an annual report
        annual-list=list_reports: list annual reports with readiness
        annual-section-upsert: write an annual report section
        annual-section-transition: mark a section ready or back to draft
        | keep min_section_chars
        | help_text min_section_chars=clinic's own minimum section chars; required for ready
        annual-section-list: list annual report sections | optional report_id
        annual-figure-add: add a manual annual report figure
        annual-figure-update: correct a figure (clears verification)
        annual-figure-verify: verify a figure (not the preparer)
        annual-figure-list: list annual report figures | optional report_id
        """),
    (annual_pack, """
        annual-collect-figures=collect_figures: collect system figures for the period
        annual-pack=data_pack: annual report data pack
        annual-pack-write: write the data pack as Markdown or JSON (0600)
        report-annual=annual_overview: annual reports overview and publication posture
        """),
)
# fmt: on
