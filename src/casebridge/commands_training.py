"""Round-17 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import original_documents, petty_cash, supplies, training_bookings
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (petty_cash, """
        petty-float-add: add a petty cash float with a named custodian
        petty-float-close: close an empty, fully reconciled float
        petty-transaction=record_transaction: record a top-up, spend or refund
        petty-transaction-correct=correct_transaction: correct amount, category or words from today
        petty-transaction-void: void a petty cash transaction with a reason
        petty-reconcile=reconcile_float: independent count of a float (never the custodian)
        petty-variance-resolve: resolve a reconciliation variance with a note
        petty-float-list: list petty floats with derived balances
        report-petty: balances, spend, stale reconciliations and variances
        | keep days | required reconcile_stale_days
        | help_text reconcile_stale_days=clinic's own stale-reconciliation target in days
        """),
    (supplies, """
        supply-item-add: add a consumables inventory item | keep reorder_level,target_level
        supply-item-transition: discontinue (zero stock) or reactivate an item
        supply-movement=record_movement: record receipt, issue, adjustment or write-off
        supply-count=count_item: physical count against derived stock
        supply-count-resolve=resolve_count_variance: resolve a count variance (records adjustment)
        supply-item-list: list supply items with stock posture
        report-supplies: reorder needs, out of stock and count variances
        """),
    (training_bookings, """
        training-course-add: add a draft external training course
        | keep capacity,cost_cents,cpd_minutes
        training-course-transition: open, cancel or complete a course
        training-book=book_course: book a staff place (waitlists at capacity)
        training-booking-cancel: cancel a booking (promotes the waitlist)
        training-attendance=mark_attendance: mark a booked place attended or no-show
        training-course-list: list courses with booking posture
        report-training: fill rates, waitlists, no-shows and committed cost
        """),
    (original_documents, """
        original-register=register_document: register a client's original document held
        | required storage_location
        | order reference,kind,received_by_staff_id,storage_location,description,matter_id,
          person_id,received_on,due_return_on,note
        original-move=move_document: move a held original to a new storage location
        original-return=return_document: return an original (identity check required)
        original-lost=report_lost: report an original lost (supervisor/coordinator)
        original-found=report_found: record a lost original found
        original-list=list_documents: list original documents with custody events
        report-originals: held, overdue-return and lost originals
        """),
)
# fmt: on
