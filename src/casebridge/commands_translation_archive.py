"""Round-19 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import access_adjustments, archive_boxes, translation_jobs, vehicle_pool
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (translation_jobs, """
        translation-job-add: request a written translation job
        translation-job-start: mark a translation job in progress
        translation-job-deliver: record a translation job delivered
        translation-job-check: second staff member checks a delivered job
        translation-job-cancel: cancel an open translation job
        translation-job-extend=extend_due: extend an open job due date with a reason
        translation-job-list: list written translation jobs
        report-translation: overdue, awaiting-check and cost by language pair
        """),
    (archive_boxes, """
        archive-box-add: seal an off-site archive box
        archive-box-hold=set_legal_hold: set or release a box legal hold
        | rename release>legal_hold | negate legal_hold | extra legal_hold:flag+unused
        | order box_id,legal_hold,release,note
        archive-box-destroy: destroy a box past retention review, no hold
        archive-retrieval-request: request an archive box back
        archive-retrieval-record: record received/returned/cancelled retrieval
        archive-box-extend-retention=extend_retention: extend retention review, never earlier
        archive-box-list: list archive boxes with review posture
        archive-retrieval-list: list archive retrievals
        report-archive: review-due, destruction-eligible and overdue returns
        """),
    (vehicle_pool, """
        vehicle-add: add a clinic pool vehicle
        vehicle-transition: active/maintenance/retired vehicle transition
        vehicle-book: book a pool vehicle for a named driver
        vehicle-booking-complete: complete a booking with odometer readings
        vehicle-booking-cancel: cancel a vehicle booking
        vehicle-defect-report: report a vehicle defect by severity
        vehicle-defect-resolve: resolve a vehicle defect
        vehicle-service=record_service: record a service and next due dates
        vehicle-list: list pool vehicles with bookable posture
        vehicle-booking-list: list vehicle bookings
        vehicle-defect-list: list vehicle defects
        report-vehicles=vehicle_report: bookable vehicles, critical defects and distance
        """),
    (access_adjustments, """
        adjustment-add: request a reasonable adjustment for a person or staff
        | order kind,detail,person_id,staff_id,requested_on,note
        adjustment-decide: agree (with review date) or decline an adjustment
        adjustment-review: review an agreed adjustment continue/change/end
        adjustment-end: end an adjustment with a note | required note | order adjustment_id,note,on
        adjustment-detail-update: update the agreed adjustment detail
        adjustment-list: list reasonable adjustments
        adjustment-review-list: list reviews for one adjustment
        report-adjustments: awaiting decision, review overdue and agreed by kind
        """),
)
# fmt: on
