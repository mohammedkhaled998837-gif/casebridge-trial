# Duty rota, onboarding, workplace safety, backups

Round 15 adds four operations subsystems. None of them provides
legal advice or makes employment, safety-reporting or IT decisions:
they record what staff decided and flag what is overdue.

## Duty rota

A rota period (`rota-period-add`) covers one team for up to the clinic's own `--max-period-days`
with a required number of staff per day. Shifts (`rota-shift-add`)
record start/end as minutes from midnight; overlapping shifts for
the same person are refused, as is any pattern leaving under 11
hours of rest between shifts on adjacent days. Publishing
(`rota-period-transition --status published`) requires at least one
shift and full required cover on every day of the period — the
period detail lists `coverage_gaps` so gaps are visible while
drafting. On a published rota, a shift changes hands only through
`rota-swap-request` plus `rota-swap-decide` by a supervisor or
coordinator who is neither party; approval re-checks overlap and
rest for the new holder. Cancelling a published shift requires a
reason. Closing a period completes its shifts and is blocked by
undecided swaps. `report-rota` shows current/upcoming periods,
stale drafts (started but never published), coverage gaps, pending
swaps and current-period minutes per staff member.
`rota-period-clone` copies a period's live shifts into a new draft
at a date offset, re-checking activity, overlap and rest. The rota
never calculates pay.

## Staff onboarding and probation

`onboarding-start` seeds a standard induction checklist — contract
and right-to-work copies, payroll details, IT account request,
safeguarding and confidentiality training, systems walkthrough,
buddy introduction, shadowing — with due dates derived from the
start date (capped at probation end). Buddy and manager must be
different people, neither of them the new starter, and a staff
member may have only one open case. Mandatory tasks need an
evidence note to complete (`onboarding-task-complete`) and can be
waived only by a supervisor/coordinator with a reason
(`onboarding-task-waive`); clinics add their own tasks with
`onboarding-task-add`. Probation reviews (`day_30`, `day_60`,
`final`, `extension`) are held by a supervisor/coordinator who is
neither the starter nor the buddy. Only a final review can record
`passed`/`not_passed`; a final or extension review can extend
probation to a recorded new end date (never beyond one year in
total, summary required). `onboarding-complete` requires every
mandatory task settled and a passed final review.
`onboarding-reviews-auto` schedules day-30/day-60/final reviews
derived from the case dates (skipping kinds already scheduled).
`report-onboarding` flags overdue tasks and reviews and probation
endings within 14 days (or already passed with the case still
open). Review summaries and evidence notes never export as CSV.

## Workplace safety incidents

`safety-incident-report` logs injuries, near misses, property
damage, security and ill-health incidents affecting staff,
volunteers and visitors — distinct from the restricted
safeguarding log, which concerns clients. Medical detail is never
stored. Each incident has a unique reference, kind and severity.
Investigation is assigned to someone other than the reporter
(`safety-incident-assign`); corrective actions
(`safety-action-add`) have owners and due dates and move the
incident to `action_plan`. Closure requires a closure note, no
open actions, an investigator for high/critical incidents, and —
where staff flagged `external_report_required` — a recorded
external report (`safety-external-report`). Whether an external
report is legally required is a determination staff record;
Casebridge does not make it. Triage targets by severity are the
clinic's own choice, required on `report-safety`
(`--critical-triage-days`, `--high-triage-days`,
`--medium-triage-days`, `--low-triage-days`) and echoed in the
report; the program invents none. They drive the overdue flags in
`report-safety`, which also aggregates by kind/severity and
near-miss share and a monthly trend by occurred month. Descriptions and location detail never export as
CSV and never appear in the attention list or audit details.

## Backup jobs and restore tests

Each `backup-job-add` attaches to a registered IT system with a
schedule (daily/weekly/monthly), retention window, encryption flag,
owner and restore-test interval. Runs (`backup-run-record`) record
success/partial/failure with size and duration; failures must say
why and successes must record a non-zero size. A job is *stale*
only against the clinic's own required `--stale-after-days` target
on `report-backups` (the program invents no schedule table;
`backup-job-list` without one reports stale as not assessed, and a
job that never succeeded is shown as that fact), and consecutive
failures form a failure streak. Restore tests
(`backup-restore-test`) prove a backup can be read back: the
tester is never the job owner, a passed test must verify at least
one record, and a job with no passed test inside its interval is
flagged due. `report-backups` lists stale and failing jobs,
restore tests due, unencrypted active jobs, active IT systems
with no active backup job at all, and runs past their retention
window that are eligible for pruning (Casebridge reports them; it
never deletes backups; `backup-prune-report` totals the
reclaimable bytes). Backup contents, credentials and secrets
are never stored; `checksum_ref` is an opaque reference kept
elsewhere and never exports as CSV.

## Cross-cutting

Attention, health counts, Prometheus gauges and CSV register
exports cover all four subsystems. Schema v16; v1–v15 export
bundles import with the round-15 tables empty.
