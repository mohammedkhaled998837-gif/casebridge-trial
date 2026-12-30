"""Round-11 command declarations.

Parser arguments and dispatch derive from the domain function
signatures via command_spec; only signature-external facts are
declared here."""

from . import complaints, grant_milestones, limitation, probono
from .command_spec import groups

# fmt: off
COMMANDS = groups(
    (probono, """
        probono-member-add: add a pro bono panel member | keep capacity
        | help_text issue_areas=comma-separated issue areas
        | help_text exclusions=semicolon-separated names they cannot act for/against
        probono-member-list: list pro bono panel members with load
        probono-member-transition: pause/reactivate/record a panel member as left
        probono-match=match_candidates: explainable match shortlist for a matter
        | optional matter_id
        probono-offer=offer_placement: offer a matter to a panel member
        probono-placement-resolve: accept/decline/complete/withdraw a placement
        probono-placement-list: list pro bono placements
        report-probono: panel capacity, stale offers and coverage gaps
        | keep stale_offer_days
        | help_text stale_offer_days=clinic's own stale-offer target in days
        """),
    (limitation, """
        limitation-add=add_entry: diary a staff-entered key date for a matter
        | required warning_days
        | help_text warning_days=clinic's own warning offsets in days, comma-separated, e.g. 45,10
        limitation-list=list_entries: list limitation diary entries with bands
        limitation-acknowledge=acknowledge_entry: record that a diary entry was checked
        limitation-resolve=resolve_entry: mark a diary entry actioned or closed
        | required close_note
        limitation-supersede=supersede_entry: replace a diary date, keeping the chain
        | required source_note
        report-limitation=diary_report: diary bands, unacknowledged and escalated entries
        """),
    (complaints, """
        complaint-add: record a service complaint | required ack_target_days,response_target_days
        | help_text ack_target_days=clinic's own acknowledgement target in days
        | help_text response_target_days=clinic's own response target in days
        complaint-assign=assign_handler: assign an independent complaint handler
        complaint-transition: acknowledge/investigate/respond/escalate/close
        complaint-action-add: add a learning action to a complaint
        complaint-action-resolve: progress/complete/drop a learning action
        complaint-list: list complaints with target posture
        report-complaints: complaint targets, outcomes and learning actions
        """),
    (grant_milestones, """
        milestone-add: add a grant milestone | keep weight
        milestone-start: start a pending or missed milestone
        milestone-submit: submit a milestone with evidence
        milestone-verify: independently verify a submitted milestone
        milestone-waive: waive a milestone with a recorded reason
        milestone-missed=mark_missed: mark a past-due milestone missed
        milestone-list: list grant milestones
        milestone-progress=grant_progress: weighted completion for one grant | optional grant_id
        report-milestones: overdue, blocked and upcoming milestones
        """),
)
# fmt: on
