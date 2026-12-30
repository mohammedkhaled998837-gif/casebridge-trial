"""Round-20 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import first_aid, post_room, utilities, visitor_log
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (visitor_log, """
        visitor-sign-in=sign_in: sign a visitor in with host and badge
        visitor-sign-out=sign_out: sign a visitor out
        visitor-extend=extend_visit: extend expected departure with a reason
        visitor-list=list_visits: list visitor visits
        report-visitors=visitor_report: on-site rollcall, overstayed and visits by purpose
        """),
    (post_room, """
        franking-top-up=top_up_franking: add franking credit
        mail-prepare=prepare_dispatch: prepare an outgoing mail or courier dispatch
        mail-send=send_dispatch: send a prepared dispatch
        mail-outcome=record_outcome: record delivered, returned or lost
        mail-cancel=cancel_dispatch: cancel a prepared dispatch
        mail-list=list_dispatches: list mail dispatches
        report-post: delivery overdue, postage by service, franking balance
        """),
    (first_aid, """
        first-aid-add=add_equipment: register first-aid equipment
        first-aid-check=record_check: record an equipment check pass or fail
        first-aid-use=record_use: record a use; restock then required
        first-aid-retire=retire_equipment: retire first-aid equipment
        first-aid-list=list_equipment: list first-aid equipment with ready posture
        first-aid-check-list: list checks for one equipment item
        report-first-aid: overdue checks, out of service, premises coverage
        """),
    (utilities, """
        meter-add: register a utility meter with its tariff
        meter-retire: retire a utility meter
        meter-reading=record_reading: record a meter reading
        meter-reading-list: list readings for one meter
        utility-bill-add: record a utility bill for a period
        utility-bill-outcome=record_bill_outcome: mark a bill paid or disputed
        meter-list: list utility meters with latest usage
        utility-bill-list: list utility bills with derived variance
        report-utilities: usage, overdue and estimated bills, variance
        """),
)
# fmt: on
