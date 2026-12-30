# Involvement, recruitment, records and the annual report

Round 8 adds four operational subsystems. All are administration
only: panels shape the service (never a member's case), recruitment
tracks readiness to volunteer, records govern retention and
destruction under policies the clinic itself sets, and the annual
report assembles what the clinic publishes about itself.

## Service-user involvement panels

A panel (`panel-create`) has a focus area, a facilitator, a meeting
cadence and a target membership. Members join by invitation
(`panel-member-add`); a person link is optional — a display name is
enough — and a member can only become active with recorded consent
to contact. Accessibility needs and expense eligibility are stored
per member so participation is practical, not just invited.

Meetings are scheduled per panel (`panel-meeting-schedule`, one per
day) and attendance or apologies recorded per member
(`panel-attendance`). A meeting can only be marked held when it is
quorate: at least half the active members attended. Recommendations
come from held meetings (`panel-recommendation-add`); accepting one
requires a named owner and a due date, and implementing or rejecting
one requires a written response back to the panel. Proposed items
unanswered past the clinic's own `--unanswered-target-days` choice
(no program default) and accepted items past their due date surface
in `report-involvement`; the attention report judges them by the
clinic attention window. A
panel cannot close while recommendations are still unanswered.

Expense claims (`panel-expense-claim`) cover travel, childcare,
carer, meals and accessibility costs in integer cents. Claims over
2500 cents need a receipt reference. Claims move submitted →
approved/rejected → paid.

`report-involvement` shows, per panel: active members against
target, attendance rate, next meeting due from the cadence (and
whether it is overdue), recommendations by status with overdue and
unanswered lists, and expenses by status.

## Volunteer recruitment pipeline

The volunteer pipeline (applicant → active, training-gated) already
existed; round 8 adds the front door. Campaigns
(`campaign-create`) have a role, channel, target recruits and a
window; applications (`application-add`) tie a volunteer to an open
campaign inside its window. Applications move applied → screening →
interview → offered → accepted (or rejected/withdrawn at any point),
with days-in-stage and stale flags (over 30 days undecided).

Interviews are structured: motivation, availability and
communication scored 1–5 with a recommend/reserve/not-recommended
outcome. Completing an interview advances a screening application to
the interview stage. An offer requires a completed interview that
recommends the applicant. Acceptance additionally requires verified,
current reference and identity checks (`check-request`,
`check-transition`): checks are requested, received, then verified
by a named staff member, may expire (`check-expire` sweeps them),
and overdue checks surface in the report and attention list.
Accepting an application moves a brand-new volunteer into screening
so the two pipelines stay in step. A campaign cannot close with
undecided applications.

Recruitment events (info evenings) track registrations against
attendance, capped by venue capacity. `report-recruitment` shows
campaign funnels and target progress, conversion and
acceptance-of-decided rates, median days to acceptance, stale
applications, overdue/expiring checks, interview no-show rate,
event totals and source effectiveness. Stale means days in stage
past the clinic's own required `--stale-target-days`; the program
invents no target, and `application-list` without one reports stale
as not assessed.

## Records: schedule reviews and destruction batches

Retention policies and items already existed; round 8 adds the
governance around them. The schedule itself is reviewed on a cycle
(`schedule-review-start`): every active policy needs a keep, amend
or retire decision (`schedule-review-decision`), amend/retire need a
rationale, and completing the review (`schedule-review-complete`)
applies amendments and retirements and sets the next review date
(default twelve months). Only one review can be open at a time.

Destruction happens in batches. A planned batch
(`destruction-batch-create`) collects retention items that fall due
by the batch date (`destruction-batch-add-item`); held items, items
not yet due and items already in another live batch are refused.
Approval (`destruction-batch-approve`) needs at least one pending
item, a method and a named approver. Completion
(`destruction-batch-complete`) needs a witness who is not the
approver; a legal hold placed after approval blocks completion
until that item is excluded with a reason
(`destruction-batch-exclude-item`). Each destroyed item is written
to the immutable destruction log, and the batch receives a
certificate reference (`CB-DEST-…`) whose fingerprint can be
re-verified from the log at any time
(`destruction-certificate-verify`). Items destroyed before batches
existed can be logged with `destruction-log-backfill`.

`retention-forecast` buckets retained items by the month they fall
due (with overdue and on-hold counts), and `report-records`
summarises review posture, batches by status, due items not yet in
a batch, log totals and the forecast. Nothing is ever deleted:
destruction is a recorded, witnessed event.

## Annual report data pack

An annual report (`annual-create`) covers a period of at most a
year (calendar year by default), with a summary, a preparer and a
publication target. Sections (`annual-section-upsert`) cover chair,
CEO, service, finance, governance, impact, involvement, volunteers
and looking ahead; chair, service, finance, governance, impact and
looking ahead are required. A section can be marked ready only against the clinic's own stated
minimum length (`annual-section-transition --status ready
--min-section-chars N`); there is no program-invented minimum, and
editing a ready section returns it to draft.

Figures (`annual-figure-add`) are integer values with a source.
`annual-collect-figures` counts system figures from live records
inside the period — intakes, matters opened/closed, sessions,
outreach, volunteers, feedback, panel meetings and implemented
recommendations, recruitment acceptances, records destroyed, board
decisions implemented, impact measurements. The matters-closed
outcome breakdown is collected as its own figures beside the
headline total, so it is verified and approved with it. Recollecting
refreshes unverified system figures but never overwrites a verified
one.
Verification (`annual-figure-verify`) must be by a staff member who
did not prepare the report; correcting a figure clears its
verification.

Approval (`annual-transition --status approved`) requires the
readiness checks to pass — summary present, required sections ready,
figures present and all verified — plus a named board member.
Publication follows approval; once approved, sections and figures
freeze, and the pack shows the saved outcome breakdown rather than
a live recount, so reopening a matter afterwards cannot make the
pack contradict its approved total. If the saved breakdown does
not add up to the approved figure, exporting the pack is refused
until the approval is cancelled back to review
(`annual-transition --status in_review`, which clears the approver
and date), the figures are corrected and re-verified, and the
report is approved again. `annual-pack` returns the structured data pack (report,
readiness, sections, figures, matters by issue area and outcome,
involvement/recruitment/records/impact totals) and
`annual-pack-write` renders it as Markdown or JSON to a `0600` file.
`report-annual` shows readiness and publication posture per year.

## Attention, health and exports

The attention report now includes overdue panel meetings,
unanswered/overdue recommendations, stale applications, overdue and
expiring checks, overdue schedule reviews, due items not in a
batch, and overdue annual-report publication. Health counts and
Prometheus gauges cover active panels, unanswered recommendations,
open applications, overdue checks and unpublished annual reports.
CSV register exports add panels, panel_members, recommendations,
campaigns, applications, checks, destruction_log and
annual_figures (written `0600`). Schema v9; v1–v8 export bundles
still import with the new tables defaulted empty.
