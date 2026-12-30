"""Round-21 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import cleaning, fire_safety, helpdesk, ppe
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (fire_safety, """
        fire-equipment-add: register fire safety equipment
        fire-check=record_check: record an equipment check pass or fail
        fire-equipment-retire: retire fire equipment
        fire-equipment-list: list fire equipment with ready posture
        fire-check-list: list checks for one equipment item
        fire-drill-record: record an evacuation drill
        fire-drill-close: close a drill follow-up | required note
        fire-drill-list: list evacuation drills
        report-fire: overdue checks, service, drills and follow-ups
        """),
    (cleaning, """
        cleaning-schedule-add: add a cleaning schedule
        cleaning-schedule-status=set_schedule_status: pause, resume or end a cleaning schedule
        cleaning-schedule-list: list cleaning schedules
        cleaning-visit-schedule: schedule a cleaning visit
        cleaning-visit-outcome=record_visit_outcome: record completed, missed or cancelled
        cleaning-visit-list: list cleaning visits
        cleaning-issue-report: report a cleaning issue | required detail
        | order reported_by_staff_id,detail,category,severity,reported_on,premises_id,schedule_id
        cleaning-issue-resolve: resolve a cleaning issue
        cleaning-issue-list: list cleaning issues
        report-cleaning: completion, quality and open issues
        """),
    (helpdesk, """
        helpdesk-ticket-add: raise an internal IT helpdesk ticket
        | keep category,priority,opened_on,due_on
        | required category,priority,opened_on,due_on
        | help_text category=clinic's own ticket category, never assumed
        | help_text priority=clinic's own priority grading, never assumed
        | help_text due_on=clinic's own response due date, never invented
        | defaults detail=
        helpdesk-assign=assign_ticket: assign a helpdesk ticket
        helpdesk-status=set_ticket_status: move a ticket through its lifecycle
        helpdesk-escalate=escalate_ticket: raise ticket priority, tightening its due date
        | keep due_on | required due_on
        | help_text due_on=clinic's tightened due date, never invented
        helpdesk-update=add_update: add an append-only ticket update
        helpdesk-list=list_tickets: list helpdesk tickets
        helpdesk-update-list: list updates for one ticket
        report-helpdesk: overdue, unassigned and SLA posture
        """),
    (ppe, """
        ppe-item-add: register PPE stock
        ppe-restock=restock_item: add stock to a PPE item
        ppe-item-retire: retire a PPE item with nothing outstanding
        ppe-issue=issue_item: issue PPE to staff
        ppe-return=return_item: return issued PPE
        ppe-write-off=write_off_issue: write off outstanding PPE as consumed
        ppe-list=list_items: list PPE items with derived availability
        ppe-issue-list: list PPE issues
        report-ppe: reorder, expiry and outstanding stock
        """),
)
# fmt: on
