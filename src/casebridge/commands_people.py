"""People command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import impact, interpreter_qa, partnerships, settings, wellbeing
from .command_spec import ExtraArg, groups, override

# fmt: off
COMMANDS = groups(
    (impact, """
        outcome-add: add an impact outcome
        outcome-transition: mark outcome achieved/retired/active | optional status
        outcome-list: list impact outcomes
        indicator-add: add an impact indicator | floats target_value,baseline_value
        indicator-measure=record_measurement: record an indicator measurement | floats value
        indicator-retire: retire an indicator
        indicator-list: list indicators with attainment
        evidence-add: record impact evidence
        evidence-list: list impact evidence records
        report-impact: impact outcomes, progress and evidence
        """),
    (wellbeing, """
        wellbeing-checkin=record_checkin: record a staff wellbeing check-in (1-5)
        caseload-load: open matters vs capacity per staff member
        wellbeing-trend=staff_trend: one staff member's recent check-in scores
        caseload-review-start: start a caseload balancing review
        caseload-propose=propose_transfers: propose transfers off overloaded staff
        caseload-decide=decide_action: apply or reject a proposed transfer
        caseload-review-complete: complete a caseload review
        caseload-review-show=review_detail: show a caseload review and actions
        caseload-review-list: list caseload reviews
        """),
    (interpreter_qa, """
        credential-add: record an interpreter credential
        credential-verify: mark a credential verified
        credential-list: list interpreter credentials
        interpreter-review=record_review: record observed-practice review (1-5)
        interpreter-review-list: list observed-practice reviews
        credential-deactivate: deactivate an interpreter credential
        interpreter-feedback=log_feedback: log interpreter feedback
        interpreter-feedback-resolve: resolve interpreter feedback
        interpreter-feedback-list: list interpreter feedback by severity
        interpreter-eligibility=eligibility: check interpreter booking eligibility
        """),
    (wellbeing, override(
            "report-wellbeing",
            "wellbeing report using the clinic choices file",
            "wellbeing_report",
            exclude=("choices",),
            required=(
                "days",
                "priority_emergency_weight",
                "priority_high_weight",
                "priority_normal_weight",
                "priority_low_weight",
            ),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: wellbeing.wellbeing_report(
                store, as_of=args.as_of, days=args.days,
                choices=settings.load_user_choices(args.choices_file),
                priority_emergency_weight=args.priority_emergency_weight,
                priority_high_weight=args.priority_high_weight,
                priority_normal_weight=args.priority_normal_weight,
                priority_low_weight=args.priority_low_weight,
            ),
        )),
    (interpreter_qa, override(
            "report-interpreter-qa",
            "interpreter QA using the clinic choices file",
            "qa_report",
            exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: interpreter_qa.qa_report(
                store, as_of=args.as_of,
                choices=settings.load_user_choices(args.choices_file),
            ),
        )),
    (partnerships, """
        mou-create: create a partnership memorandum
        mou-transition: sign/activate/expire/terminate an MOU | optional status
        mou-list: list partnership memoranda
        commitment-add: add an MOU commitment
        commitment-complete: complete/drop an MOU commitment
        commitment-list: list MOU commitments
        protocol-add: add/version a joint-working protocol
        protocol-list: list joint protocols for an MOU
        report-partnerships=partnership_report: MOUs, commitments and protocol coverage
        """),
)
# fmt: on
