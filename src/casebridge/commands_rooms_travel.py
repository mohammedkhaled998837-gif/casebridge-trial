"""Round-16 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import appraisals, rooms, site_keys, travel
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (rooms, """
        room-add: add a bookable room at a premises | keep capacity
        room-transition: close or reopen a room
        room-list: list rooms with booking posture
        room-book: book a room (clash and capacity checked) | keep attendees
        room-book-series=book_series: book a repeating series atomically
        | keep attendees,interval_days
        room-booking-cancel: cancel a room booking with a reason
        room-booking-resolve: mark a booking completed or no-show
        room-booking-list: list room bookings
        room-available=find_available: rooms free in a window, smallest sufficient first
        | keep attendees
        report-rooms: room utilisation, no-shows and confidentiality flags | keep days
        """),
    (appraisals, """
        appraisal-cycle-add: add a draft appraisal cycle
        appraisal-cycle-transition: open or close an appraisal cycle
        appraisal-cycle-list: list appraisal cycles with completion
        appraisal-schedule: schedule a staff appraisal (reviewer is never self)
        appraisal-objective-add: add an objective (weights capped at 100%%) | keep weight_pct
        appraisal-objective-outcome=record_objective_outcome: record an objective outcome
        appraisal-self-review=submit_self_review: record the staff self-review submission
        appraisal-hold: hold the appraisal and record the rating
        appraisal-complete: complete a held appraisal (objectives settled)
        appraisal-cancel: cancel an appraisal with a reason
        appraisal-carry-over=carry_over_objectives: copy carried-over objectives to the next
          appraisal
        appraisal-list: list appraisals with objectives
        report-appraisals: cycle completion, overdue and rating counts
        """),
    (travel, """
        travel-claim-add: add a draft staff travel/mileage claim
        | keep distance_km,rate_cents_per_km,other_costs_cents
        | help_text rate_cents_per_km=integer minor units per km (45 means 0.45 in USD)
        travel-claim-submit: submit a draft travel claim
        travel-claim-decide: approve/reject a claim (never the claimant)
        travel-claim-pay: record payment of an approved claim
        travel-claim-withdraw: withdraw a draft/submitted claim
        travel-claim-list: list travel claims with aging
        travel-summary: approved/paid travel totals by month, staff, mode
        travel-stale-drafts=stale_drafts: draft claims never submitted | keep days
        report-travel: claims awaiting decision/payment, overdue against the clinic targets
        | keep decision_target_days,payment_target_days
        """),
    (site_keys, """
        key-add: add a site key/fob/card to the register
        key-issue: issue an available key to a staff member
        key-return: record a key return
        key-lost=report_lost: report a key lost (stays visible on the register)
        key-found: record a lost key found
        key-retire: retire a key that is not issued
        key-list: list site keys with holders
        key-audit: reconcile a physical key count against the register | rename codes>counted_codes
        | help_text codes=comma-separated codes in the cabinet | split_csv counted_codes
        report-keys: key holders, overdue returns and lost keys
        """),
)
# fmt: on
