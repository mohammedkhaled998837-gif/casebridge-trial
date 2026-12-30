# Equality, language access, supervision, funder packs

Four operational subsystems. None of them records case substance or
provides legal advice; equality data in particular never feeds
intake screening, eligibility, or matter decisions.

## Equality monitoring aggregates

A profile (`equality-profile-set`) records protected
characteristics — age band, gender, ethnicity, disability, religion,
sexual orientation, caring responsibility — **only with live
consent**. Declined, withdrawn, or not-asked profiles stay
`unknown` in every dimension, and `equality-profile-withdraw`
erases every characteristic in the same write that records the
withdrawal. Bulk listing (`equality-profile-list`) returns consent
metadata only; showing one profile is audit-logged.

`report-equality` is aggregate-first:

- Category counts below `--small-cell-threshold` (default 5) are
  suppressed — no count, no share — so an aggregate can never
  single out a person.
- Shares use consented profiles with a substantive answer to that
  dimension as the denominator; `unknown`/`prefer_not_to_say` are
  reported as non-response, with a per-dimension response rate.
- Recorded population benchmarks (`equality-benchmark-set`, share
  in basis points with a source) produce a representation ratio per
  category; ratios under 0.8 are listed as under-represented.
- Equality characteristics are deliberately absent from CSV
  register exports; they leave the database only inside a full
  JSON export or as suppressed aggregates.

`equality-action-create` turns a disparity into owned work with a
due date; completion requires evidence, dropping requires a
reason, and overdue actions surface in `report-attention`.

## Language access planning

Demand is measured from recorded person languages. A plan
(`language-plan-create`, one active per period) holds provisions
per language and channel — interpreter, bilingual staff, phone,
video, translated materials — each `planned`, `in_place` (provider
required except for materials), `gap`, or `retired`, with capacity
and cost. Activating a plan requires at least one provision;
closing an active plan requires a review note.

Translated materials (`language-material-add`) carry version,
reviewed date, and review-due date; publishing requires a review
date, and published materials past review surface in the report
and the attention list. Individual language requests
(`language-request-log`) record context and fulfilment so unmet
need is counted, with wait days per request.

`report-language` joins demand to cover (staff languages,
interpreter languages, in-place provisions), lists languages with
no cover as gaps, computes demand-weighted coverage in basis
points against the active plan's target, and reports request
fulfilment rate and mean wait.

## Casework supervision sessions

An arrangement (`supervision-arrangement-create`) names a
supervisee and a supervisor who must hold a supervisor/coordinator
role; nobody supervises themselves, and each caseworker has at
most one active arrangement. Sessions are scheduled on the
arrangement cadence and marked held (duration required, matters
reviewed and wellbeing-discussed recorded, no case substance),
cancelled (reason required), or no-show. Actions come only from
held sessions, default to the supervisee as owner, defer only with
a new due date, and complete only with evidence. Ending an
arrangement is refused while actions are open.

`report-supervision` computes next-due from the last held session
plus cadence, lists overdue arrangements (a future scheduled
session clears overdue), names caseworkers with no active
arrangement, and shows supervisor load and compliance.

## Funder reporting packs

A pack (`funder-pack-create`) is one grant reporting obligation
for one period, seeded with narrative/financial/outputs/outcomes
requirements unless `--no-defaults`. Requirements are marked
ready with an evidence reference or waived with a reason; optional
requirements do not block submission. Figures are entered manually
(`funder-figure-set`, editing clears verification) or collected
from live aggregates for the period (`funder-figure-collect`:
intakes, matters opened/closed, sessions held, grant spend,
unmet language requests, supervision sessions) — verified figures
are never overwritten by a recollect. Verification is independent:
the pack preparer cannot verify its figures.

Submission is gated: every required requirement ready or waived,
at least one verified figure, and a submission reference. A
returned pack requires funder feedback, goes back to review, and
resubmits with the submission count preserved. Funder queries
attach from review onwards, require a response to answer, and
block acceptance while open. `funder-pack-render` writes a
Markdown pack (0600 with `--path`); `report-funder-packs` shows
readiness, overdue packs, and open/overdue queries.
