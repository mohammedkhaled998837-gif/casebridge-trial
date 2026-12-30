"""Core command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import (
    checklists,
    intakes,
    matters,
    observability,
    partners,
    recurrence,
    scheduling,
    sessions,
    settings,
    waitlist,
)
from .command_spec import ExtraArg, groups, override
from .errors import ValidationError

# fmt: off
COMMANDS = groups(
    (observability, override(
            "init",
            "create or migrate the database",
            "health",
            custom=lambda store, actor, args: {"database": str(store.path), "status": "ready"},
        )),
    (observability, """
        health=health: database integrity, schema and aggregate counts
        status=health: alias for health
        metrics=metrics_text: aggregate counts in Prometheus text format
        """),
    (intakes, override(
            "intake-screen",
            "run eligibility and conflict screening with the clinic choices file",
            "screen_intake",
            exclude=("choices",),
            extra=(ExtraArg("choices_file", required=True,
                            help="JSON file with your clinic's own published choices"),),
            custom=lambda store, actor, args: intakes.screen_intake(
                store, actor, args.intake_id, screener_id=args.screener_id,
                choices=settings.load_user_choices(args.choices_file),
            ),
        )),
    (intakes, """
        staff-list: list active staff | exclude active_only
        staff-deactivate: deactivate a staff member with no open matters
        interpreter-add: add an interpreter | keep modes | defaults modes=in_person,phone,video
        interpreter-list: list interpreters
        person-add: record a person seeking help | defaults contact=
        person-update=update_person: correct a person | rename name>full_name
        | defaults name=;contact=;language=
        person-list: list persons
        intake-add: record a new intake | rename issue>issue_area,adverse>adverse_parties
        | keep urgency | help_text adverse=adverse party name; repeatable
        | defaults urgency=normal;adverse=[] | append adverse
        intake-adverse-add=add_adverse_party: add an opponent, recheck conflict
        intake-list: list intakes
        intake-show=get_intake: show one intake
        intake-accept: accept a screened intake and open a matter | defaults override_reason=
        intake-decline: decline an intake with a reason
        """),
    (intakes, override(
            "staff-add",
            "add a staff member; capacity from --capacity or clinic choices file",
            "add_staff",
            exclude=("capacity",),
            extra=(
                ExtraArg("capacity", integer=True, required=False,
                         help="this staff member's own capacity"),
                ExtraArg("choices_file", required=False,
                         help="JSON clinic choices; staff_capacity used if no --capacity"),
            ),
            custom=lambda store, actor, args: intakes.add_staff(
                store, actor, name=args.name, role=args.role, languages=args.languages,
                capacity=args.capacity if args.capacity is not None else (
                    settings.load_user_choices(args.choices_file).staff_capacity
                    if args.choices_file else (_ for _ in ()).throw(
                        ValidationError("give --capacity or --choices-file with staff_capacity"))
                ),
            ),
        )),
    (waitlist, """
        waitlist-add=enqueue: place a screened intake on the triage queue
        | help_text queue=queue name; defaults to the intake issue area
        waitlist-list: list waitlist entries ranked by triage score
        waitlist-offer-next=offer_next: offer a place to the highest-ranked offerable entry
        | keep valid_days
        waitlist-expire-offers=expire_offers: return lapsed offers to waiting
        waitlist-accept=accept_offer: accept an offered entry and open its matter
        waitlist-remove=remove_entry: remove a waiting or offered entry with a reason
        report-waitlist: per-queue waitlist counts and longest wait
        """),
    (matters, """
        matter-list: list matters
        matter-show=get_matter: show one matter with its checklist
        matter-assign: assign a matter lead
        matter-priority=set_matter_priority: set matter priority
        matter-hold: put a matter on hold
        matter-resume: resume a held matter
        matter-close: close a settled matter | help_text outcome=administrative outcome code
        | defaults force_reason=;outcome=
        matter-outcome=record_outcome: record the outcome code of a closed matter
        | rename on>recorded_on
        deadline-add: add a deadline to a matter
        deadline-list: list deadlines
        deadline-resolve: mark a deadline done, missed or waived | defaults note=
        """),
    (recurrence, """
        deadline-rule-add=create_rule: add a recurring deadline rule to a matter
        deadline-rule-list: list recurring deadline rules
        deadline-rule-show=get_rule: show a rule with its occurrence chain
        deadline-rule-pause: pause a recurring deadline rule
        deadline-rule-resume: resume a paused deadline rule
        deadline-rule-end: end a recurring deadline rule
        deadline-generate=generate_due: spawn all rule occurrences due by a date
        deadline-chain=chain_for_deadline: show the occurrence chain containing a deadline
        """),
    (matters, """
        document-list: list a matter's document checklist
        document-add: add a checklist document | rename optional>required | negate required
        document-receive: mark a document received
        document-verify: verify a received document
        document-waive: waive a document or mark it not applicable
        """),
    (checklists, """
        checklist-template-add=create_template: define a document checklist template for an issue
          area
        | rename issue>issue_area,item>items,optional_item>optional_items
        | help_text item=required document; repeatable | help_text optional_item=optional document
        | defaults description=;item=[];optional_item=[] | append item,optional_item
        checklist-template-list: list checklist templates | rename issue>issue_area
        checklist-template-show=get_template: show a checklist template with items
        checklist-template-item-add: add an item to a template | rename optional>required
        | negate required | exclude sort_order
        checklist-template-item-remove: remove an item from a template
        checklist-template-deactivate: retire a checklist template
        checklist-apply=apply_template: apply a template to a matter (missing documents only)
        checklist-template-seed=seed_default_templates: create default templates from the built-in
          checklists
        checklist-template-clone: copy a template under a new name
        checklist-progress: required-document completion for a matter
        """),
    (scheduling, """
        appointment-book: book an appointment | keep mode,max_appointment_hours
        | required max_appointment_hours
        | help_text max_appointment_hours=clinic's own longest appointment in hours
        | help_text starts_at=ISO datetime with timezone | defaults mode=in_person;location=
        appointment-list: list appointments
        appointment-resolve: complete, no-show or cancel an appointment
        """),
    (sessions, """
        session-create: schedule a clinic session with seat capacity
        | rename issue>issue_area,staff_id>staff_ids | keep mode
        | help_text starts_at=ISO datetime with timezone
        | defaults mode=in_person;location=;staff_id=[] | append staff_id
        session-list: list clinic sessions | rename issue>issue_area
        session-show=get_session: show a session with bookings and language needs
        session-assign-staff=assign_staff: assign staff to a session | keep role
        | defaults role=support
        session-assign-interpreter=assign_interpreter: book an interpreter for a language at a
          session
        session-book: book a seat (waitlists when full)
        session-book-waitlist=book_waitlist_entry: book a waitlisted intake into a session
        session-booking-resolve: mark a booking attended, no-show or cancelled | defaults note=
        session-cancel: cancel a session and its open bookings
        session-complete: complete a session after attendance is recorded
        session-resize: change session capacity (promotes waitlist)
        report-sessions=session_report: session utilisation and attendance
        report-interpreter-needs=interpreter_needs: scheduled sessions with uncovered languages
        """),
    (scheduling, """
        referral-add: refer an intake or matter to another organisation
        | help_text organisation=required unless --partner-id is given | defaults organisation=
        | order organisation,partner_id,reason,sent_on,intake_id,matter_id,follow_up_on
        | not_required organisation
        referral-list: list referrals
        referral-update: update a referral's status | defaults outcome=
        """),
    (partners, """
        partner-add: add a partner organisation for referrals | rename issues>issue_areas
        | keep response_target_days | required response_target_days
        | help_text issues=comma-separated issue areas covered
        | help_text response_target_days=clinic's own response target in days
        | defaults contact=;issues=
        partner-list: list partner organisations | rename issue>issue_area
        partner-show=get_partner: show a partner with referral counts
        partner-deactivate: retire a partner with no open referrals
        partner-update: update partner contact, coverage or response target
        | rename issues>issue_areas
        referral-followup-add: schedule a follow-up on an open referral | defaults note=
        referral-followup-complete: complete a follow-up, optionally chaining the next
        referral-followup-list: list referral follow-ups with overdue flags
        referral-followup-snooze: move a pending follow-up later | defaults note=
        report-partners=partner_report: per-partner referral aging vs response target
        """),
)
# fmt: on
