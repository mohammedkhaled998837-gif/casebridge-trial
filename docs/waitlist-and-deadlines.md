# Waitlist triage and recurring deadlines

## Why a queue

Screening tells the clinic who it *can* help; capacity decides who it
can help *now*. The waitlist makes that ordering explicit, explainable,
and auditable instead of living in a spreadsheet sorted by whoever
shouted last.

## Ranking

Every waiting entry shows its score components:

- **Urgency**: the clinic states `--urgency-low-points`,
  `--urgency-normal-points`, `--urgency-high-points` and
  `--urgency-emergency-points`; none is assumed (example below uses
  10/30/60/100).
- **Aging**: the clinic states `--aging-points-per-day` and
  `--aging-cap-days` on every ranking command; neither is assumed.
  For example at 2 per day capped at 90 days, a normal intake waiting
  45 days (30 + 90) outranks a fresh high (60).
- **Eligibility**: the clinic states `--eligibility-within-points`,
  `--eligibility-borderline-points`, `--eligibility-over-points` and
  `--eligibility-unassessed-points`; none is assumed.

Ties break by longest waiting, then entry id. Scores order offers;
they do not assess merits or eligibility, which remain staff
decisions made at screening and acceptance.

## Offers

`waitlist-offer-next` offers to the highest-ranked *offerable* entry.
Entries with a conflict hit or over-band income are skipped and
reported in the `skipped` list — never silently dropped. An offer
expires after `--valid-days`, a clinic choice with no assumed value; `waitlist-expire-offers`
returns lapsed offers to waiting with the original enqueue date, so
aging credit survives. Accepting an offer opens the matter through
the normal acceptance path (checklist, capacity-checked lead) and
marks the entry accepted in the same transaction.

## Recurring deadlines

A deadline rule (`deadline-rule-add`) repeats on a fixed cadence:
occurrence *n* is due `anchor_on + interval_days × (n − 1)`. Rules
end by `--end-on`, by `--max-occurrences`, when staff end them, or
when the matter closes.

- Creating a rule spawns occurrence 1.
- Resolving an occurrence (done, or missed/waived with its note)
  spawns the next occurrence, linked by `parent_deadline_id`. The
  cadence anchors to the previous *due* date, so resolving late does
  not drift the schedule.
- `deadline-generate --until DATE` is catch-up after downtime: it
  spawns every missing occurrence due by that date, in chain order.
  It is idempotent; running it twice creates nothing the second time.
- Paused rules neither chain nor generate. Resuming and generating
  backfills the gap.

Examples: monthly status checks (`--interval-days 30`), quarterly
filings (`--interval-days 91 --kind filing`), weekly document chases
(`--interval-days 7 --kind document --max-occurrences 6`).
