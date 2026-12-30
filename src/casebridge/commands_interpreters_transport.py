"""Round-18 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import client_transport, confidential_waste, interpreter_bookings, lone_working
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (client_transport, """
        transport-batch-add: add a client transport voucher batch
        | order code,face_value_cents,quantity,mode,supplier_id,purchased_on,expires_on,note
        transport-batch-close: close a batch with no outstanding vouchers
        transport-issue=issue_voucher: issue a voucher to a client
        transport-resolve=resolve_voucher: resolve a voucher redeemed/expired/cancelled/lost
        transport-expire-sweep=expire_vouchers: expire issued vouchers past their expiry
        transport-batch-list: list voucher batches with derived stock
        transport-voucher-list: list issued transport vouchers
        report-transport: outstanding value, low stock and past-expiry vouchers
        """),
    (lone_working, """
        lone-work-plan=plan_session: plan a lone-working session with a named buddy
        | required location_detail,max_session_hours
        | order staff_id,buddy_staff_id,location_detail,starts_at,expected_back_at,
          max_session_hours,kind,note
        | help_text max_session_hours=clinic's own longest lone-working session in hours
        lone-work-start=start_session: start a planned lone-working session
        lone-work-checkin=check_in: check in, optionally extending expected return
        lone-work-complete=complete_session: complete a lone-working session (back safe)
        lone-work-cancel=cancel_session: cancel a planned lone-working session
        lone-work-escalate=escalate_session: buddy/supervisor escalates an overdue session
        lone-work-list=list_sessions: list lone-working sessions with check-ins
        report-lone-work: active, overdue and escalated lone-working sessions
        """),
    (interpreter_bookings, """
        agency-add: add an external interpreter agency
        agency-transition: suspend/close/reactivate an agency (no live bookings)
        agency-booking-request: request an agency interpreter booking
        | required max_booking_hours
        | order agency_id,language,requested_by_staff_id,starts_at,ends_at,max_booking_hours,
          mode,matter_id,person_id,
          note
        | help_text max_booking_hours=clinic's own longest agency booking in hours
        agency-booking-confirm: confirm with named interpreter and reference
        agency-booking-resolve: complete/cancel/no-show an agency booking
        agency-list: list interpreter agencies with booking counts
        agency-booking-list: list agency interpreter bookings
        report-agency-interpreters=agency_report: unconfirmed, past-unresolved and cost by language
        """),
    (confidential_waste, """
        waste-bin-add: add a confidential-waste bin
        waste-bin-fill=record_fill: record how full a confidential-waste bin is
        waste-bin-retire: retire an empty confidential-waste bin
        waste-collection-schedule: schedule a confidential-waste collection
        waste-collection-record: record collected/missed/cancelled collection
        waste-bin-list: list confidential-waste bins with fill posture
        waste-collection-list: list confidential-waste collections
        report-waste: full bins, overdue collections and collected weight
        """),
)
# fmt: on
