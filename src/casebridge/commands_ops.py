"""Operations command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import attention, feedback, funding, national, retention, settings, volunteers
from .command_spec import ExtraArg, groups, override

# fmt: off
COMMANDS = groups(
    (volunteers, """
        volunteer-add: record a volunteer applicant | help_text skills=comma-separated issue areas
        | defaults contact=;languages=;skills=;source=;hours_per_week=0
        volunteer-list: list volunteers
        volunteer-show=get_volunteer: show a volunteer with training/supervision posture
        volunteer-transition: move a volunteer along the pipeline | defaults reason=
        | option_names to_status>to
        volunteer-update: update volunteer contact/languages/skills/hours
        volunteer-supervisor=assign_supervisor: assign a volunteer's supervisor
        volunteer-training-schedule: schedule volunteer training
        | extra kind:required,course:required,scheduled_on:required,trainer_id:integer
        volunteer-training-complete: complete scheduled training | defaults note=
        | extra completed_on:required,valid_months:integer,note==
        volunteer-training-record: record completed (e.g. external) training
        | extra kind:required,course:required,completed_on:required,valid_months:integer,
          trainer_id:integer
        volunteer-training-list: list training records
        | extra volunteer_id:integer,status,expiring_before,as_of
        volunteer-supervision-add=record_supervision: record a supervision session | keep outcome
        | defaults outcome=satisfactory;note=
        volunteer-hours-log: log volunteer hours | defaults note=
        report-volunteers=volunteer_report: volunteer pipeline, readiness and hours
        report-volunteer-coverage: active coverage by skill/language, supervisor loads
        """),
    (funding, """
        programme-add: add a clinic programme | rename issue>issue_area | defaults description=
        programme-list: list programmes
        programme-show=get_programme: show a programme with funding totals
        programme-update: update programme issue area or description | rename issue>issue_area
        programme-deactivate: retire a programme with no open grants
        grant-add: record a funding grant application | keep currency
        | defaults currency=;reference=;note=
        grant-list: list grants
        grant-show=get_grant: show a grant with budget lines and burn rate
        grant-transition: move a grant applied/awarded/active/closed | option_names to_status>to
        grant-budget=set_budget_line: set a grant budget category allocation
        grant-virement=vire_budget: move budget allocation between categories
        grant-expense=add_expense: record an expense against a grant
        grant-expense-correct=correct_expense: replace an amount today, retaining the purchase day
        grant-expense-void: void an expense (kept for audit)
        grant-expenses=list_expenses: list grant expenses
        grant-payment-schedule: schedule a funder instalment | defaults reference=;note=
        grant-payment-receive: record an instalment received | defaults reference=
        grant-payments=list_payments: list grant instalments with overdue flags
        report-funding: per-programme funding posture and attention flags
          | floats overspend_margin_percent
        """),
    (feedback, """
        survey-create: create an anonymised feedback survey | rename issue>issue_area
        | defaults response_target=0
        survey-list: list feedback surveys
        survey-show=get_survey: show a survey with response count
        survey-transition: open or close a survey | option_names to_status>to
        survey-clone: copy a survey definition as a new draft
        feedback-add=add_response: record an anonymised feedback response
        | rename recommend>would_recommend,issue>issue_area | keep channel,language
        | help_text overall=1-5 | help_text token=invitation token; stored only as a hash
        | defaults channel=paper;language=en;comment= | yes_no would_recommend
        | choices recommend=yes+no
        feedback-comments=list_comments: free-text comments for staff review | keep limit
        | defaults limit=100
        report-feedback: aggregate satisfaction with small-cell suppression
        | keep small_cell_threshold | required small_cell_threshold | integer small_cell_threshold
        report-feedback-csv=write_feedback_csv: write aggregate feedback report as CSV (0600)
        | keep small_cell_threshold | required small_cell_threshold | integer small_cell_threshold
        """),
    (retention, """
        retention-policy-set: set a retention policy for a record type | keep action
        | defaults action=review;description=
        retention-policy-list: list retention policies
        retention-policy-seed=seed_default_policies: seed example policies (review before use)
        retention-policy-deactivate: deactivate a retention policy
        retention-generate=generate_schedule: generate retention items for terminal records
        retention-list=list_items: list retention items | yes_no legal_hold
        | choices legal_hold=yes+no
        retention-show=get_item: show a retention item
        retention-hold=place_hold: place a legal-hold flag on a retention item
        retention-release=release_hold: release a legal-hold flag
        retention-archive=archive_item: archive a retention item
        retention-destroy=destroy_item: record destruction of a retention item
        retention-extend: extend retention after review
        report-retention: retention due list, holds and posture | keep within_days
        | required within_days
        retention-export-csv=write_retention_csv: export retention schedule as CSV (0600)
        """),
    (attention, override(
            "report-attention",
            "coordinator attention list using the clinic choices file",
            "attention_report",
            exclude=("choices", "country"),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: attention.attention_report(
                store, as_of=args.as_of,
                choices=settings.load_user_choices(args.choices_file),
                country=national.selected(),
            ),
        )),
)
# fmt: on
