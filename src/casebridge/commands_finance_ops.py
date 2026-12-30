"""Round-14 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import disbursements, donations, it_access, settings, timesheets
from .command_spec import ExtraArg, groups, override

# fmt: off
COMMANDS = groups(
    (donations, """
        appeal-add: add a draft fundraising appeal | keep target_cents
        appeal-transition: activate/close/cancel a fundraising appeal
        appeal-list: list fundraising appeals with target progress
        donor-add: add a donor record
        donor-transition: activate/do-not-contact/archive a donor
        donor-merge: merge a duplicate donor into the surviving record
        donor-list: list donors with giving totals
        donation-record: record a donation (anonymous without a donor)
        donation-transition: receive/refund/fail a donation
        donation-thank: record that a donor was thanked
        donation-list: list donations with thanking posture
        pledge-add: add a recurring donation pledge
        pledge-transition: pause/resume/cancel a pledge
        pledge-list: list pledges with overdue flags
        report-donations: appeal progress, restrictions, pledges, thanking
        """),
    (timesheets, """
        timesheet-create: create a weekly timesheet (Monday start) | keep contracted_minutes
        | required max_week_minutes
        | help_text max_week_minutes=clinic's own longest recorded week in minutes
        timesheet-entry-add: add a time entry to an editable timesheet
        | required max_day_minutes,max_week_minutes
        | help_text max_day_minutes=clinic's own longest recorded day in minutes
        | help_text max_week_minutes=clinic's own longest recorded week in minutes
        timesheet-entry-remove: remove a time entry from an editable sheet
        timesheet-copy-week=copy_week: copy another week's entries into an empty sheet
        | required max_day_minutes,max_week_minutes
        | help_text max_day_minutes=clinic's own longest recorded day in minutes
        | help_text max_week_minutes=clinic's own longest recorded week in minutes
        timesheet-submit: submit a timesheet for approval
        timesheet-decide: approve/reject a timesheet (supervisor, never self)
        timesheet-lock: lock an approved timesheet for payroll
        timesheet-list: list timesheets with totals and overtime
        report-timesheets: missing/awaiting/approved sheets for a week
        """),
    (disbursements, override(
            "disbursement-decide", "approve/reject a disbursement (never the requester)",
            "decide_disbursement", exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: disbursements.decide_disbursement(
                store, actor, args.disbursement_id, decision=args.decision,
                decided_by_staff_id=args.decided_by_staff_id,
                choices=settings.load_user_choices(args.choices_file),
                on=args.on, note=args.note or "",
            ),
        )),
    (disbursements, override(
            "expense-claim-submit", "submit a client expense claim", "submit_expense_claim",
            exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: disbursements.submit_expense_claim(
                store, actor, person_id=args.person_id, description=args.description,
                amount_cents=args.amount_cents, category=args.category or "travel",
                matter_id=args.matter_id, expense_on=args.expense_on,
                receipt_ref=args.receipt_ref or "", note=args.note or "",
                choices=settings.load_user_choices(args.choices_file),
            ),
        )),
    (disbursements, override(
            "expense-claim-decide", "approve/reject a client expense claim", "decide_expense_claim",
            exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: disbursements.decide_expense_claim(
                store, actor, args.claim_id, decision=args.decision,
                decided_by_staff_id=args.decided_by_staff_id,
                choices=settings.load_user_choices(args.choices_file),
                on=args.on, note=args.note or "",
            ),
        )),
    (disbursements, """
        disbursement-request: request a matter disbursement
        disbursement-pay: pay an approved disbursement
        disbursement-recovery=record_recovery: record money recovered against a disbursement
        disbursement-write-off=write_off_disbursement: write off a disbursement (supervisor, with
          reason)
        disbursement-list: list disbursements with recovery posture
        expense-claim-pay: pay an approved client expense claim
        expense-claim-list: list client expense claims
        matter-costs=matter_cost_summary: all case costs for one matter
        report-disbursements: commitments, recovery and expense posture
        """),
    (it_access, """
        it-system-add: register an IT system (never store secrets)
        | keep licence_seats,annual_cost_cents,review_interval_days
        it-system-transition: retiring/retired/active an IT system
        it-system-renew=renew_licence: renew a system licence (seats/cost optional)
        it-system-list: list IT systems with seat/renewal/review posture
        | keep renewal_window_days
        | help_text renewal_window_days=clinic's own renewal window in days; omitted = not assessed
        access-grant: grant a staff member access to a system
        access-revoke: revoke an access grant with a reason
        access-expire=expire_grants: expire grants past their expiry date
        access-deprovision=deprovision_staff: revoke every active grant a staff member holds
        access-list=list_grants: list access grants with expiry posture
        access-review-create: open an access review over live grants
        access-review-decide=decide_review_item: keep/revoke one access review item
        access-review-resolve: complete (applies revocations) or cancel a review
        access-review-list: list access reviews with pending items
        report-it-access: systems, seats, renewals, reviews and grants
        | keep renewal_window_days
        | help_text renewal_window_days=clinic's own renewal window in days
        """),
)
# fmt: on
