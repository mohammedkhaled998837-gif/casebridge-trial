"""Round-9 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import (
    equality,
    funder_figures,
    funder_packs,
    language_access,
    language_materials,
    supervision,
)
from .command_spec import ExtraArg, groups, override

# fmt: off
COMMANDS = groups(
    (equality, """
        equality-profile-set: record an equality profile under consent
        equality-profile-withdraw: withdraw consent and erase characteristics
        equality-profile-show: show one equality profile (audit-logged)
        equality-profile-list: list profile consent metadata only
        equality-benchmark-set: set a population benchmark share | integer population_share_bp
        equality-benchmark-list: list equality benchmarks
        equality-action-create: create an equality action
        equality-action-transition: progress/complete/drop an equality action
        equality-action-list: list equality actions with overdue flags
        report-equality: suppressed aggregates vs benchmarks | keep small_cell_threshold
        | required small_cell_threshold | integer small_cell_threshold
        """),
    (language_access, """
        language-plan-create: create a language access plan
        language-plan-transition: activate/close a language access plan
        language-plan-list: list language access plans
        language-provision-add: add a language provision to a plan
        language-provision-transition: move a provision planned/in-place/gap/retired
        language-provision-list: list language provisions
        """),
    (language_materials, """
        language-material-add: register a translated material
        language-material-transition: publish/review/withdraw a material
        language-material-list: list translated materials with review flags
        language-request-log: log a language support request
        language-request-transition: fulfil/mark unmet/cancel a request
        language-request-list: list language requests with wait days
        report-language: demand vs cover, gaps, fulfilment
        """),
    (supervision, """
        supervision-arrangement-create: create a casework supervision arrangement
        supervision-arrangement-transition: pause/resume/end an arrangement
        supervision-arrangement-list: list supervision arrangements
        supervision-session-schedule: schedule a supervision session
        supervision-session-transition: mark a session held/cancelled/no-show
        | defaults matters_reviewed=0 | integer duration_minutes
        supervision-session-list: list supervision sessions
        supervision-action-add: add an action from a held session
        supervision-action-transition: complete/defer/drop a supervision action
        supervision-action-list: list supervision actions with overdue flags
        report-supervision: overdue, unsupervised, supervisor load
        """),
    (funder_packs, """
        funder-pack-create: create a funder reporting pack for a grant
        | rename no_defaults>with_defaults | negate with_defaults
        funder-pack-transition: review/submit/accept/return a pack
        funder-pack-list: list funder packs with readiness
        funder-pack-show=pack_detail: show a pack with requirements, figures, queries
        """),
    (funder_packs, override(
            "funder-pack-render",
            "render a pack as Markdown",
            "render_pack",
            extra=(ExtraArg("path", unused=True),),
            custom=lambda store, actor, args: (
                funder_packs.write_pack(store, args.pack_id, args.path)
                if args.path
                else funder_packs.render_pack(store, args.pack_id)
            ),
        )),
    (funder_packs, """
        funder-requirement-add: add a pack requirement | rename optional>required | negate required
        funder-requirement-transition: mark a requirement ready/waived/pending
        funder-requirement-list: list pack requirements
        """),
    (funder_figures, """
        funder-figure-set: set a manual pack figure | integer value
        funder-figure-collect: collect system figures for the pack period
        funder-figure-verify: independently verify a pack figure
        funder-figure-list: list pack figures
        funder-query-add: record a funder follow-up query
        funder-query-transition: respond/close/reopen a funder query
        funder-query-list: list funder queries with overdue flags
        """),
    (funder_packs, """
        report-funder-packs=funder_pack_report: pack readiness, overdue, open queries
        """),
)
# fmt: on
