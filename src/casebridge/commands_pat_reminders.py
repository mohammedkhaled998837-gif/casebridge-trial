"""Round-22 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import library, parking, pat_testing, reminders
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (pat_testing, """
        pat-appliance-add: register a portable appliance for PAT testing
        pat-test=record_test: record a PAT test pass or fail
        pat-appliance-retire: retire a PAT appliance
        pat-list=list_appliances: list PAT appliances with derived due dates
        pat-test-list: list tests for one appliance
        report-pat: overdue, out-of-service and due-soon appliances
        """),
    (reminders, """
        reminder-add: schedule an appointment reminder
        reminder-attempt=record_attempt: record a reminder attempt outcome
        reminder-confirm: record client confirmation of a sent reminder
        reminder-cancel: cancel a scheduled or sent reminder
        reminder-list: list appointment reminders
        reminder-attempt-list: list attempts for one reminder
        report-reminders: overdue, unconfirmed and failed reminders
        """),
    (parking, """
        parking-bay-add: register a parking bay
        parking-bay-status=set_bay_status: take a bay out of service or return it
        parking-bay-list: list parking bays
        parking-permit-add: grant a parking permit for a date range
        parking-permit-revoke: revoke a parking permit with a reason
        parking-permit-list: list parking permits
        report-parking: free bays, live and expiring permits
        """),
    (library, """
        library-item-add: register a resource library item
        library-add-copies=add_copies: add copies of a library item
        library-item-withdraw: withdraw a library item with no loans out
        library-list=list_items: list library items with derived availability
        library-loan=loan_item: loan a library copy to staff
        library-return=return_loan: return a library loan
        library-lost=mark_lost: mark a library loan lost
        library-loan-list: list library loans
        report-library: availability, outstanding and overdue loans
        """),
)
# fmt: on
