# Pro bono panel, limitation diary, complaints, grant milestones

Operations only. None of these subsystems gives legal advice, assesses
the merits of a case, or determines eligibility. They coordinate
people, diary dates staff entered themselves, track how complaints
were handled, and track funder deliverables.

## Pro bono panel matching

Panel members (`probono-member-add`) record issue areas, languages,
capacity (concurrent placements), firm/contact and exclusions —
semicolon-separated names they have told the clinic they cannot act
for or against. `probono-match --matter-id` returns an explainable
shortlist: issue coverage (+40), client language (+25), free capacity
(+20), and a fair-rotation deduction after completed placements.
Members who are paused/left, at capacity, outside the issue area, or
whose exclusions match the client or an adverse party (name folding
matches the conflict check) are listed with blockers, never silently
dropped. A coordinator decides; `probono-offer` re-checks eligibility,
refuses duplicates and refuses a second accepted placement on a
matter. Placements resolve to accepted/declined (reason required)/
completed (hours in minutes)/withdrawn. Offers unanswered longer than the clinic's own stale target
(`report-probono --stale-offer-days`, required) are stale; the
attention report judges them by the clinic attention window. The
program invents no target. The report also lists issue areas with
no active panel cover. A member cannot be
recorded as left with open placements.

## Limitation-date diary

The key date is entered by clinic staff from their own file
(`limitation-add --key-date --warning-days --source-note`).
Casebridge never calculates a limitation period and never checks
whether a date is legally correct. Warning offsets are the clinic's
own required choice (`--warning-days 45,10`); the program invents
none. They derive bands:
watch, warning, critical (inside the tightest offset), overdue.
`limitation-acknowledge` records who checked the entry and when; an
entry inside its final warning window with no acknowledgement since
that window opened is escalated in `report-limitation` and the
attention report. Entries resolve to actioned/closed with a mandatory
note, or are superseded by a corrected date with a mandatory source
note, keeping the chain (`supersedes_id`) for audit.

## Complaints handling

Complaints (`complaint-add`) carry category, channel, severity and
acknowledgement/response targets in days, both required as the
clinic's own targets (`--ack-target-days --response-target-days`);
the program invents neither. The handler
must be independent: assigning the lead of a linked matter is refused.
Lifecycle: received → acknowledged → investigating → responded
(response summary and outcome required) → closed; escalation can
interrupt and return to investigating. Closing requires an outcome
(withdrawn may close without a response) and no open learning
actions. Learning actions (`complaint-action-add`) need evidence to
complete. `report-complaints` shows overdue acknowledgements and
responses, unassigned open complaints, overdue learning actions,
medians for days to acknowledge/respond, and counts by category and
outcome. Complaint summaries never export as a CSV register (metadata
only). Safeguarding concerns belong in the restricted safeguarding
log, not here.

## Grant milestone tracking

Milestones (`milestone-add`) attach to a grant with kind
(deliverable/report/payment_condition/review/other), due date (not
after the grant ends), owner, weight and an optional dependency on
another milestone of the same grant. Submission requires an evidence
reference and is blocked while the dependency is unverified or
unwaived. Verification must come from someone other than the
submitter. Waiving requires a recorded reason; past-due pending or
in-progress milestones can be marked missed and later restarted.
`milestone-progress` reports weighted completion per grant (waived
counts as done, since the funder agreed), plus overdue, blocked and
awaiting-verification lists. `report-milestones` aggregates across
grants with a 30-day horizon. Money stays in the funding module.
