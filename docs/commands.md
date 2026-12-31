# Command reference

Global options come before the command:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" [--json] [--log-level INFO] <command> ...
```

- `--db` — SQLite path (default `casebridge.db`, created `0600`).
- `--actor` — required for every change; must name an active staff member
  (name or `staff:<id>`); recorded in the audit log.
- `--json` — machine-readable output on stdout; errors as JSON on stderr.
- `--log-level` — structured JSON logs (structlog) on stderr:
  `DEBUG`, `INFO`, `WARNING`, `ERROR`. Defaults to
  `$CASEBRIDGE_LOG_LEVEL` or `WARNING`. Logs never contain client data.

Exit codes: `0` success, `1` domain refusal / not found / partial CSV
import, `2` unusable input or environment.

## Operations

| Command | Purpose |
|---|---|
| `init` | Create or migrate the database |
| `health` / `status` | Integrity check, schema version, aggregate counts, problems |
| `metrics` | Aggregate counts in Prometheus text exposition format |
| `audit-list [--entity E] [--limit N]` | Recent audit entries |

## People and intakes

| Command | Purpose |
|---|---|
| `staff-add --name --role --languages --capacity` | Add staff (attorney/paralegal/intake_worker/supervisor/coordinator) |
| `staff-list`, `staff-deactivate ID` | Roster; deactivation blocked while leading open matters |
| `interpreter-add --name --languages [--modes]`, `interpreter-list [--language]` | Interpreter roster |
| `person-add --name --language --household-size --monthly-income-cents [--contact]` | Record a person |
| `person-list` | List persons |
| `person-update ID [--name] [--language] [--household-size] [--monthly-income-cents] [--contact]` | Correct a person; same checks as the screen, name/household/income edits invalidate screening |
| `intake-add --person-id --issue --summary --received-on [--urgency] [--adverse NAME]...` | Record an intake |
| `intake-adverse-add ID --name NAME` | Add an opponent learned later; screened intakes recheck conflict at once, a hit waits `conflict_pending` for a supervisor; after acceptance it is still recorded and alerts a supervisor |
| `intake-list [--status]`, `intake-show ID` | Inspect intakes |
| `intake-screen ID --screener-id --choices-file clinic-choices.json` | Eligibility band + two-direction conflict check |
| `intake-accept ID --title --opened-on [--lead-staff-id] [--override-reason --supervisor-id]` | Open a matter with its checklist |
| `intake-decline ID --reason` | Decline with a recorded reason |

## Waitlist and triage

| Command | Purpose |
|---|---|
| `waitlist-add --intake-id --enqueued-on --aging-points-per-day --aging-cap-days --eligibility-within-points --eligibility-borderline-points --eligibility-over-points --eligibility-unassessed-points --urgency-low-points --urgency-normal-points --urgency-high-points --urgency-emergency-points [--queue]` | Queue a screened intake (queue defaults to issue area) |
| `waitlist-list --aging-points-per-day --aging-cap-days --eligibility-within-points --eligibility-borderline-points --eligibility-over-points --eligibility-unassessed-points --urgency-low-points --urgency-normal-points --urgency-high-points --urgency-emergency-points [--queue] [--status] [--as-of]` | Ranked by triage score with score components |
| `waitlist-offer-next --offered-on --valid-days --aging-points-per-day --aging-cap-days --eligibility-within-points --eligibility-borderline-points --eligibility-over-points --eligibility-unassessed-points --urgency-low-points --urgency-normal-points --urgency-high-points --urgency-emergency-points [--queue]` | Offer to the top offerable entry; blocked entries are skipped and reported |
| `waitlist-expire-offers --as-of` | Return lapsed offers to waiting (aging credit kept) |
| `waitlist-accept ENTRY --title --opened-on --aging-points-per-day --aging-cap-days --eligibility-within-points --eligibility-borderline-points --eligibility-over-points --eligibility-unassessed-points --urgency-low-points --urgency-normal-points --urgency-high-points --urgency-emergency-points [--lead-staff-id]` | Accept an offer; opens the matter |
| `waitlist-remove ENTRY --reason --aging-points-per-day --aging-cap-days --eligibility-within-points --eligibility-borderline-points --eligibility-over-points --eligibility-unassessed-points --urgency-low-points --urgency-normal-points --urgency-high-points --urgency-emergency-points` | Remove with a recorded reason |
| `report-waitlist [--as-of]` | Per-queue counts and longest wait |

Triage score = urgency points (low 10, normal 30, high 60, emergency
100) + 2 points per day waited (capped at 90 days) + eligibility
points (within +10, over −20). See `docs/waitlist-and-deadlines.md`.

## Matters, deadlines, documents

| Command | Purpose |
|---|---|
| `matter-list [--status] [--lead-staff-id]`, `matter-show ID` | Inspect matters |
| `matter-assign ID --lead-staff-id` | Capacity- and role-checked assignment |
| `matter-priority ID --priority` | Set priority |
| `matter-hold ID --reason`, `matter-resume ID` | Hold/resume |
| `matter-close ID --closed-on --reason [--force-reason] [--outcome CODE]` | Closure rules enforced |
| `matter-outcome ID --outcome CODE --on DATE` | Record/correct outcome of a closed matter |
| `deadline-add --matter-id --title --kind --due-on [--owner-id]` | One-off deadline |
| `deadline-list [--matter-id] [--status] [--due-before]` | List deadlines |
| `deadline-resolve ID --outcome done\|missed\|waived --on [--note]` | Resolve; missed/waived need a note; recurring occurrences chain |
| `document-list MATTER`, `document-add --matter-id --name [--optional]` | Checklist |
| `document-receive ID --received-on`, `document-verify ID --verified-by` | Document flow |
| `document-waive ID --reason [--not-applicable]` | Waive a document |

## Recurring deadline rules

| Command | Purpose |
|---|---|
| `deadline-rule-add --matter-id --title --kind --interval-days --anchor-on [--end-on] [--max-occurrences] [--owner-id]` | Create a rule; spawns occurrence 1 |
| `deadline-rule-list [--matter-id] [--status]`, `deadline-rule-show ID` | Rules with occurrence chains |
| `deadline-rule-pause ID`, `deadline-rule-resume ID`, `deadline-rule-end ID` | Rule lifecycle |
| `deadline-generate --until DATE` | Catch-up: spawn all occurrences due by a date (idempotent) |
| `deadline-chain DEADLINE` | Full occurrence chain containing a deadline |

## Document checklist templates

| Command | Purpose |
|---|---|
| `checklist-template-add --name --issue [--description] [--item NAME]... [--optional-item NAME]...` | Define a template for a matter type |
| `checklist-template-list [--issue] [--include-inactive]`, `checklist-template-show ID` | Inspect templates |
| `checklist-template-item-add ID --name [--optional]`, `checklist-template-item-remove ITEM` | Maintain items (matter documents already created are kept) |
| `checklist-template-deactivate ID` | Retire a template |
| `checklist-apply ID --matter-id M` | Add missing documents only; existing ones skipped and reported; issue area must match |
| `checklist-template-seed` | Create default templates per issue area (idempotent) |
| `checklist-template-clone ID --name NAME` | Copy a template |
| `checklist-progress MATTER` | Required-document completion percentage |

## Clinic sessions

| Command | Purpose |
|---|---|
| `session-create --title --starts-at --ends-at --capacity --max-session-hours [--issue] [--mode] [--location] [--lead-staff-id] [--staff-id ID]...` | Schedule a clinic session; staff overlap-checked |
| `session-list [--status] [--issue]`, `session-show ID` | Sessions with bookings, seats free, languages still needing an interpreter |
| `session-assign-staff ID --staff-id [--role lead\|support]` | Assign staff (overlap-checked) |
| `session-assign-interpreter ID --interpreter-id --language` | Book an interpreter for one language (coverage/mode/overlap checked) |
| `session-book ID --person-id --booked-on [--intake-id\|--matter-id]` | Book a seat; waitlists with position when full; flags `interpreter_needed` |
| `session-book-waitlist ID --entry-id E --booked-on DATE` | Book a triage-waitlist intake into a session |
| `session-booking-resolve BOOKING --outcome attended\|no_show\|cancelled [--note]` | Attendance outcome; cancelling promotes the waitlist head |
| `session-cancel ID --reason`, `session-complete ID` | Cancel (bookings cancelled) / complete (attendance must be recorded) |
| `session-resize ID --capacity N` | Change capacity; growing promotes waitlist, shrinking below booked refused |
| `report-sessions` | Utilisation, waitlist and attendance per session |
| `report-interpreter-needs` | Scheduled sessions with languages still uncovered |

## Appointments and referrals

| Command | Purpose |
|---|---|
| `appointment-book --person-id --staff-id --starts-at --ends-at --purpose --max-appointment-hours [--mode] [--location] [--matter-id\|--intake-id] [--interpreter-id]` | Overlap- and interpreter-checked booking |
| `appointment-list [--staff-id] [--matter-id] [--status]` | List appointments |
| `appointment-resolve ID --outcome` | Complete / no-show / cancel |
| `referral-add --reason --sent-on [--organisation\|--partner-id] [--intake-id\|--matter-id] [--follow-up-on]` | Refer out; partner link checks issue coverage |
| `referral-list [--status]`, `referral-update ID --status [--outcome]` | Referral lifecycle |
| `partner-add --organisation --response-target-days N [--contact] [--issues a,b]` | Partner roster |
| `partner-list [--issue] [--include-inactive]`, `partner-show ID`, `partner-deactivate ID` | Partners; deactivation blocked by open referrals |
| `referral-followup-add REFERRAL --due-on [--note]` | Schedule follow-up on an open referral |
| `referral-followup-complete ID --completed-on --outcome [--next-due-on]` | Complete and optionally chain |
| `referral-followup-list [--status] [--due-before] [--today]` | Follow-ups with overdue flags |
| `partner-update ID [--contact] [--issues a,b] [--response-target-days N]` | Update a partner |
| `referral-followup-snooze ID --due-on [--note]` | Move a pending follow-up later |
| `report-partners [--today]` | Referral aging vs each partner's response target |

## Volunteers

| Command | Purpose |
|---|---|
| `volunteer-add --name --applied-on [--contact] [--languages a,b] [--skills a,b] [--source] [--supervisor-id] [--hours-per-week]` | Record an applicant |
| `volunteer-list [--status] [--skill] [--as-of]`, `volunteer-show ID [--as-of]` | Pipeline with training/supervision posture |
| `volunteer-transition ID --to STATUS --on [--reason] [--supervisor-id]` | Pipeline move; activation needs current required training + supervisor |
| `volunteer-update ID [--contact] [--languages a,b] [--skills a,b] [--hours-per-week]` | Update profile |
| `volunteer-supervisor ID --supervisor-id` | Assign supervisor |
| `volunteer-training-schedule ID --kind --course --scheduled-on [--trainer-id]` | Schedule training |
| `volunteer-training-complete ID --completed-on [--valid-months] [--note]` | Complete training |
| `volunteer-training-record ID --kind --course --completed-on [--valid-months] [--trainer-id]` | Record completed training |
| `volunteer-training-list [--volunteer-id] [--status] [--expiring-before] [--as-of]` | Training records with expiry flags |
| `volunteer-supervision-add ID --supervisor-id --held-on (--next-due-on\|--interval-days) [--outcome] [--note]` | Supervision session; next due is a clinic choice, none assumed |
| `volunteer-hours-log ID --worked-on --minutes --activity [--programme-id] [--note]` | Log hours (max 24h/day) |
| `report-volunteers [--as-of] [--since]` | Readiness gaps, overdue supervision, hours |
| `report-volunteer-coverage [--as-of]` | Ready cover by skill/language, supervisor caseloads |

## Programmes and funding

| Command | Purpose |
|---|---|
| `programme-add --name [--issue] [--description]` | Add a programme |
| `programme-list [--include-inactive]`, `programme-show ID`, `programme-update ID [--issue] [--description]`, `programme-deactivate ID` | Programmes; deactivation blocked by open grants |
| `grant-add --programme-id --funder --amount-cents [--currency] [--reference] [--applied-on] [--starts-on] [--ends-on] [--reporting-due-on]` | Record a grant application (plain amount = whole units, stored minor) |
| `grant-list [--programme-id] [--status] [--as-of]`, `grant-show ID [--as-of]` | Grants with budget lines and burn rate |
| `grant-transition ID --to STATUS [--starts-on] [--ends-on] [--reporting-due-on]` | applied/awarded/active/closed/rejected |
| `grant-budget ID --category --allocated-cents` | Set category allocation (never over-allocates) |
| `grant-virement ID --from-category --to-category --amount-cents --reason` | Move allocation between categories (total unchanged) |
| `grant-expense ID --category --amount-cents --spent-on --description [--approved-by] [--replaces ID] [--separate]` | Expense within category/total ceilings |
| `grant-expense-correct ID --reason [--amount-cents] [--category] [--description]` | Correct an expense from today and keep its purchase date |
| `grant-expense-void ID --reason [--voided-on]` | Void an expense (kept for audit) |
| `grant-expenses ID [--include-voided]` | List expenses |
| `grant-payment-schedule ID --amount-cents --due-on [--reference] [--note]` | Schedule an instalment (total capped at grant amount) |
| `grant-payment-receive ID --received-on [--reference]` | Record an instalment received |
| `grant-payments ID [--as-of]` | Instalments with overdue flags |
| `report-funding --overspend-margin-percent N --ending-within-days N [--as-of]` | Per-programme posture, cash position and attention flags; both thresholds are your clinic's choice, never invented |

## Feedback surveys

| Command | Purpose |
|---|---|
| `survey-create --title [--programme-id] [--issue] [--opens-on] [--closes-on] [--response-target]` | Create an anonymised survey |
| `survey-list [--status]`, `survey-show ID` | Surveys with response counts |
| `survey-transition ID --to open\|closed [--on]` | Open/close a survey |
| `survey-clone ID --title [--opens-on] [--closes-on]` | Copy definition as draft (responses never copy) |
| `feedback-add ID --submitted-on --overall [--access] [--communication] [--respect] [--recommend yes\|no] [--channel] [--language] [--issue] [--token] [--comment]` | Anonymised response; token stored only as a hash |
| `feedback-comments ID [--limit]` | Free-text comments for staff review |
| `report-feedback ID [--small-cell-threshold N]` | Aggregates, monthly trend, small-cell suppression |
| `report-feedback-csv ID PATH [--small-cell-threshold N]` | Same aggregates as CSV (`0600`) |

## Retention and legal holds

| Command | Purpose |
|---|---|
| `retention-policy-set --record-type --retain-months [--action] [--description]` | Set a retention policy |
| `retention-policy-list`, `retention-policy-seed`, `retention-policy-deactivate ID` | Policies; seed creates examples to review |
| `retention-generate [--recalculate]` | Generate items for terminal records (idempotent) |
| `retention-list [--status] [--record-type] [--due-before] [--legal-hold yes\|no] [--as-of]`, `retention-show ID` | Retention items |
| `retention-hold ID --reason --placed-by --placed-on` | Place a legal-hold flag (blocks archive/destroy) |
| `retention-release ID --reason --released-on` | Release a legal-hold flag |
| `retention-archive ID --archived-on` | Archive an item |
| `retention-destroy ID --destroyed-on --method --approved-by` | Record destruction (refused before retain-until) |
| `retention-extend ID --retain-until --reason` | Extend retention after review |
| `report-retention [--as-of] [--within-days]` | Due list, holds and posture |
| `retention-export-csv PATH [--as-of] [--due-only]` | Schedule as CSV (`0600`); held items excluded from due list |

## Outreach and mobile clinics

| Command | Purpose |
|---|---|
| `outreach-location-add --name [--kind] [--address] [--area] [--contact-name] [--contact] [--capacity] [--step-free] [--hearing-loop] [--partner-id] [--note]` | Add a venue (normalised name unique) |
| `outreach-location-list [--area] [--include-inactive]`, `outreach-location-show ID` | Venues; show includes visit stats |
| `outreach-location-update ID [--capacity] [--contact-name] [--contact] [--area] [--step-free/--no-step-free] [--hearing-loop/--no-hearing-loop] [--note]` | Update venue details |
| `outreach-location-deactivate ID` | Retire a venue (blocked by open visits) |
| `outreach-visit-schedule --location-id --title --starts-at --ends-at --max-visit-hours [--session-id] [--lead-staff-id] [--driver-staff-id] [--vehicle] [--travel-minutes] [--expected-attendance] [--equipment] [--note]` | Schedule a visit; venue/vehicle/staff conflicts refused |
| `outreach-visit-series --location-id --title --first-starts-at --duration-minutes --occurrences --max-visit-hours [--interval-days] ...` | Regular rota; clashes skipped and reported |
| `outreach-visit-list [--status] [--location-id] [--since] [--until]` | Visits with venue/area |
| `outreach-visit-transition ID --to confirmed\|completed\|cancelled [--actual-attendance] [--mileage-km] [--reason]` | Visit lifecycle |
| `report-outreach [--as-of]` | Upcoming/overdue visits, by-area totals, venues unvisited 90d |

## QA case-file reviews

| Command | Purpose |
|---|---|
| `qa-review-schedule --matter-id --reviewer-id --scheduled-on [--type]` | Independent review (reviewer != matter lead) with admin checklist |
| `qa-review-list [--status] [--reviewer-id] [--matter-id]`, `qa-review-show ID` | Reviews; show includes items, actions, pass rate |
| `qa-review-item ID --item KEY --result pass\|fail\|not_applicable [--note] [--on]` | Record a checklist result |
| `qa-review-item-add ID --item KEY --label` | Clinic-specific checklist item |
| `qa-action-add ID --description --owner-id --due-on`, `qa-action-complete ID --completed-on [--note]` | Corrective actions |
| `qa-review-complete ID --overall --completed-on [--summary]` | Finish scoring; failures require actions |
| `qa-review-close ID` | Close when no actions are open |
| `qa-review-sample --reviewer-id --scheduled-on [--limit] [--issue] [--type]` | Oldest unreviewed open matters first; own matters skipped |
| `report-qa [--as-of]` | Pass rate, overdue reviews/actions, never-reviewed matters |

## Safeguarding (restricted)

| Command | Purpose |
|---|---|
| `safeguarding-log --as-staff-id --category --summary --reported-on --severity --due-on [--reported-by] [--assigned-to] [--matter-id] [--location-id] [--session-id] [--immediate-action]` | Log an incident (supervisor/coordinator only); severity and due date are the clinic's own choices, never assumed or invented |
| `safeguarding-show ID --as-staff-id`, `safeguarding-list --as-staff-id [--status] [--severity] [--assigned-to]` | Restricted reads, audit-logged |
| `safeguarding-transition ID --as-staff-id --to STATUS [--assigned-to] [--external-referral-on] [--outcome] [--closed-on] [--note]` | Triage/investigate/close |
| `safeguarding-assign ID --as-staff-id --assigned-to [--due-on]` | Reassign to authorised owner |
| `safeguarding-escalations --as-staff-id [--as-of]` | Urgent open incidents, routing fields only, audited |
| `report-safeguarding [--as-of]` | Aggregate counts only, no summaries |

## Board and governance

| Command | Purpose |
|---|---|
| `board-member-add --name --appointed-on [--role] [--term-ends-on] [--contact] [--note]` | Add trustee/officer (officer roles unique) |
| `board-member-list [--include-inactive] [--as-of]`, `board-member-retire ID` | Members with term flags |
| `board-member-update ID [--term-ends-on] [--contact] [--note]` | Update term/contact |
| `governance-meeting-schedule --title --starts-at --ends-at [--kind] [--location] [--quorum]` | Schedule a meeting |
| `governance-meeting-series --title-prefix --first-starts-at --duration-minutes --occurrences [--interval-months] [--kind] [--location] [--quorum]` | Recurring calendar; clashes skipped and reported |
| `governance-meeting-show ID` | Attendance, quorum, decisions |
| `governance-attendance ID --board-member-id [--attendance] [--conflict-declared] [--conflict-note]` | Attendance/conflict declaration |
| `governance-meeting-transition ID --to held\|cancelled [--minutes-status] [--reason]` | Held requires quorum |
| `governance-decision-add ID --title [--decision] [--category] [--status] [--owner-staff-id] [--owner-board-member-id] [--due-on]` | Record a decision (held meetings only) |
| `governance-decision-implement ID --implemented-on [--note]` | Mark implemented |
| `governance-decision-list [--status] [--overdue-as-of]` | Decisions register |
| `governance-meeting-list [--status] [--kind]` | Meetings with quorum/decision counts |
| `governance-decision-defer ID --due-on [--note]` | Defer an approved decision |
| `report-governance [--as-of]` | Terms, meetings, overdue decisions, minutes |

See `docs/outreach-qa-safeguarding-governance.md`.

## Strategy, risks, premises, digital inclusion

`plan-create`, `plan-transition`, `plan-list`, `objective-add`, `objective-update`, `kpi-add`, `kpi-measure`, `kpi-retire`, `kpi-list`, `report-strategy`, `risk-add`, `risk-reassess`, `risk-close`, `risk-action-add`, `risk-action-complete`, `risk-list`, `report-risks`, `premises-add`, `premises-list`, `premises-deactivate`, `premises-check-schedule`, `premises-check-complete`, `maintenance-report`, `maintenance-transition`, `report-facilities`, `digital-session-schedule`, `digital-session-transition`, `digital-book`, `digital-attendance`, `digital-device-return`, `digital-session-list`, `report-digital`.

See `docs/strategy-risks-premises-digital.md` for rules and report shapes.

## Reports

`report-funder [--since] [--until] [--small-cell-threshold N]`
(anonymised aggregates with small-cell suppression; no names or ids),
`report-funder-csv PATH [--since] [--until]` (same report as CSV,
suppression preserved), `report-summary [--today]`, `report-caseload`,
`report-deadlines [--today] [--within-days]`,
`report-funnel [--since] [--until]`, `report-interpreters`, `report-interpreter-hours`,
`report-outcomes`,
`report-referrals [--today]`, `report-waitlist [--as-of]`,
`report-volunteers`, `report-funding`, `report-feedback ID`,
`report-retention`, `report-outreach`, `report-qa`,
`report-safeguarding`, `report-governance`, `report-attention [--as-of]`
(severity-ordered coordinator list across subsystems; see above).
Pin `--today`/`--as-of` for reproducible reports.

## Import and export

| Command | Purpose |
|---|---|
| `export PATH` / `import PATH` | Whole-database JSON (`0600`); import is all-or-nothing into an empty database; v1-v8 bundles accepted |
| `csv-import persons\|staff\|intakes\|partners\|volunteers\|programmes\|locations\|board_members PATH` | Per-row savepoints; partial import exits 1 with line-level failures |
| `csv-export persons\|staff\|intakes\|partners\|volunteers\|programmes\|locations\|board_members\|decisions\|qa_actions\|credentials\|mous\|commitments\|panels\|panel_members\|recommendations\|campaigns\|applications\|checks\|destruction_log\|annual_figures PATH` | CSV export written `0600` |

CSV columns: persons `full_name,language,household_size,monthly_income_cents[,contact]`
(a hand-written plain `2100` is 2100.00 whole units; a persons export re-imports
as-is with income written `2100.00`, and a bare-number income in a file carrying
the export `id` column is refused asking for that explicit unit, because an old
export wrote cents — `210000` meant 2100.00 — and guessing would move the money
by 100);
staff `name,role,languages,capacity[,active]` (capacity is the clinic choice, never defaulted) (languages separated by `;`; a staff export re-imports as-is, `active` 0 stays inactive);
intakes `person_id,issue_area,summary,received_on,adverse_parties[,urgency,status,person_name,person_contact]`
(adverse parties separated by `;`, a `;` inside one name written `\;`;
the column is required — an empty cell states there is no opponent,
and a file without the column, a masked `***` cell, or an unclosed
quote is refused so no opponent is silently lost;
an intake export re-imports as-is with
its adverse parties, and only `new` rows enter — a screened or decided row
fails naming `status` instead of silently resetting to new;
the export also carries `person_name`/`person_contact`, because
`person_id` is only the exporting clinic's number — import remaps
each row to the matching person in this clinic, and refuses a row
whose person is absent or ambiguous here, or an old export with no
name, instead of attaching it to whoever holds that id here); partners
`organisation,response_target_days[,contact,issue_areas,active]` (response
target is the clinic choice, never defaulted; issue areas separated
by `;`; a partner export re-imports as-is, `active` 0 stays inactive); volunteers
`full_name,applied_on[,contact,languages,skills,source,supervisor_id,hours_per_week,status]`
(languages/skills separated by `;`; a volunteer export re-imports as-is, source and
status included); programmes
`name[,issue_area,description]`; locations
`name[,kind,address,area,contact_name,contact,capacity,step_free,hearing_loop,partner_id,active,note]`
(booleans yes/no; a location export re-imports as-is, note included); board_members
`full_name,appointed_on[,role,term_ends_on,contact,active,note]`
(a board-member export re-imports as-is, note included).
Unknown or missing columns reject
the whole file before any row is imported.

## Impact, wellbeing, interpreter QA, partnerships

| Command | Purpose |
|---|---|
| `outcome-add --title [--level] [--parent-id] [--objective-id]` | Impact outcome (parent must be longer horizon) |
| `outcome-transition ID --status` | Active/achieved (needs measurement)/retired |
| `outcome-list [--level]` | Outcomes in horizon order |
| `indicator-add --outcome-id --name --target-value [--baseline-value] [--direction] [--method]` | Baseline-to-target indicator |
| `indicator-measure --indicator-id --period-start --period-end --value [--sample-size]` | Non-overlapping measurement |
| `indicator-retire ID` / `indicator-list [--outcome-id]` | Retire; list with progress and RAG |
| `evidence-add --outcome-id --title [--kind] [--strength]` / `evidence-list` | Evidence for a contribution claim; list |
| `report-impact` | Outcomes, progress, evidence, unsupported claims |
| `wellbeing-checkin --staff-id --energy --workload --support` | Daily 1-5 check-in (notes never reported) |
| `caseload-load --priority-emergency-weight --priority-high-weight --priority-normal-weight --priority-low-weight` / `wellbeing-trend ID` | Open matters vs capacity; recent check-in scores |
| `report-wellbeing --days --choices-file --priority-emergency-weight --priority-high-weight --priority-normal-weight --priority-low-weight [--as-of]` | Aggregate averages, small-cell suppressed |
| `caseload-review-start` / `caseload-propose ID` | Start review; propose transfers |
| `caseload-decide ID [--apply]` | Apply (capacity re-checked) or reject |
| `caseload-review-complete ID` / `caseload-review-show ID` / `caseload-review-list` | Complete (no undecided), inspect, list |
| `credential-add --interpreter-id [--kind] [--expires-on] [--verified-on]` | Interpreter credential |
| `credential-verify ID` / `credential-deactivate ID` / `credential-list [--expiring-within-days]` | Verify, deactivate; list with expiry flags |
| `interpreter-review --interpreter-id --accuracy --terminology --conduct` / `interpreter-review-list` | Observed practice, derived result; list reviews |
| `interpreter-feedback --interpreter-id [--severity]` / `interpreter-feedback-list` / `interpreter-feedback-resolve ID --resolution` | Feedback log, list and resolution |
| `interpreter-eligibility ID` / `report-interpreter-qa` | Eligibility reasons; coverage by language |
| `mou-create --partner-id --title [--starts-on] [--ends-on] [--review-on]` | Partnership memorandum (draft) |
| `mou-transition ID --status` | Signed/active (needs protocol)/expired/terminated |
| `mou-list [--partner-id] [--status]` | List memoranda |
| `commitment-add --mou-id --title [--side] [--due-on]` / `commitment-list` | Per-side commitment; list |
| `commitment-complete ID [--status] [--evidence-note]` | Complete needs evidence note |
| `protocol-add --mou-id --title [--area] [--response-days]` | Versioned joint protocol |
| `protocol-list --mou-id [--include-inactive]` | Active protocols by area |
| `report-partnerships [--as-of]` | Expiry, review and commitment posture |

## Involvement, recruitment, records, annual report

| Command | Purpose |
|---|---|
| `panel-create --name [--focus] [--facilitator-staff-id] [--cadence-days] [--target-members]` | Involvement panel (forming) |
| `panel-transition ID --status [--on]` | Active (needs members)/paused/closed (no unanswered recommendations) |
| `panel-list [--status]` | Panels with membership and last meeting |
| `panel-member-add --panel-id [--display-name] [--person-id] [--role] [--consent]` | Invite a member (person link optional) |
| `panel-member-transition ID --status [--on] [--consent]` | Active needs consent; pause/leave/re-invite |
| `panel-member-list [--panel-id] [--status]` | Panel members |
| `panel-meeting-schedule --panel-id --scheduled-on [--mode] [--agenda]` | Schedule a meeting (one per day) |
| `panel-attendance --meeting-id --member-id [--absent] [--apologies]` | Record attendance |
| `panel-meeting-transition ID --status [--held-on]` | Held needs quorum; or cancelled |
| `panel-meeting-list [--panel-id] [--status]` | Meetings with quorum |
| `panel-recommendation-add --panel-id --title [--category] [--meeting-id]` | Recommendation (held meetings only) |
| `panel-recommendation-transition ID --status [--owner-staff-id] [--due-on] [--response]` | Accept needs owner+due; implement/reject needs response |
| `panel-recommendation-list [--panel-id] [--status] [--as-of]` | Recommendations with overdue/unanswered flags |
| `panel-expense-claim --member-id --amount-cents [--kind] [--receipt-ref]` | Expense claim (receipt over 2500 cents) |
| `panel-expense-transition ID --status [--on]` | Approve/reject/pay |
| `panel-expense-list [--member-id] [--status]` | Expense claims |
| `report-involvement --unanswered-target-days [--as-of]` | Attendance, cadence, recommendations, expenses; unanswered judged by the clinic target |
| `campaign-create --title [--role-title] [--channel] [--target-recruits] [--starts-on] [--ends-on]` | Recruitment campaign (draft) |
| `campaign-transition ID --status` | Open/closed (no undecided applications)/cancelled |
| `campaign-list [--status]` | Campaigns with funnel and target progress |
| `application-add --campaign-id --volunteer-id [--applied-on] [--source]` | Application to an open campaign |
| `application-transition ID --stage [--on]` | Offer needs recommending interview; accept needs verified checks |
| `application-list [--campaign-id] [--stage] [--as-of] [--stale-target-days]` | Applications; stale judged only by the clinic target, omitted means not assessed |
| `interview-schedule --application-id --scheduled-on [--interviewer-staff-id]` | Schedule an interview |
| `interview-complete ID --outcome --motivation --availability --communication` | Scores 1-5; advances screening to interview |
| `interview-transition ID --status` | No-show/cancelled |
| `interview-list [--application-id] [--status]` | Interviews |
| `check-request --volunteer-id [--kind] [--due-on]` | Reference/identity/eligibility check |
| `check-transition ID --status [--verified-by-staff-id] [--expires-on]` | Received/verified (named verifier)/failed |
| `check-expire [--as-of]` | Sweep verified checks past expiry |
| `check-list [--volunteer-id] [--status] [--as-of]` | Checks with overdue/current flags |
| `recruitment-event-create --title --held-on [--campaign-id] [--capacity]` | Info event |
| `recruitment-event-complete ID --registrations --attendees` | Attendance capped by capacity |
| `recruitment-event-cancel ID` / `recruitment-event-list [--campaign-id] [--status]` | Cancel; list events |
| `report-recruitment [--as-of] --stale-target-days` | Funnel, conversion, stale against the clinic target, checks, sources |
| `schedule-review-start [--reviewed-on] [--reviewer-staff-id]` | Start retention schedule review (one open) |
| `schedule-review-decision --review-id --record-type [--decision] [--new-retain-months] [--new-action]` | Keep/amend/retire a policy |
| `schedule-review-complete ID [--completed-on] [--next-review-on]` | Apply decisions (all policies decided) |
| `schedule-review-list` | Schedule reviews with awaiting policies |
| `destruction-batch-create --title --scheduled-on [--method]` | Planned destruction batch |
| `destruction-batch-add-item --batch-id --retention-item-id` | Due, unheld items only |
| `destruction-batch-exclude-item ID --reason` | Exclude with a reason |
| `destruction-batch-approve ID --approved-by-staff-id [--method]` | Approve (needs items and method) |
| `destruction-batch-complete ID --witness-staff-id [--completed-on]` | Witnessed destruction + certificate |
| `destruction-batch-cancel ID` / `destruction-batch-list [--status]` | Cancel; list batches |
| `destruction-log-list [--batch-id] [--record-type]` | Immutable destruction log |
| `destruction-log-backfill` | Log pre-batch destructions |
| `destruction-certificate-verify ID` | Re-verify certificate fingerprint |
| `retention-forecast [--as-of] [--months]` | Items falling due by month |
| `report-records [--as-of]` | Review posture, batches, log, forecast |
| `annual-create --year [--title] [--period-start] [--period-end] [--summary]` | Annual report (draft) |
| `annual-summary ID --summary` | Set summary |
| `annual-transition ID --status [--approved-by-board-member-id] [--on]` | In review/approved (readiness+board)/published |
| `annual-list [--status]` | Reports with sections, figures, readiness |
| `annual-section-upsert --report-id --kind --title [--body]` | Write a section (edit resets to draft) |
| `annual-section-transition ID --status [--min-section-chars]` | Ready requires your clinic's own `--min-section-chars`; draft needs none |
| `annual-section-list --report-id` | Sections with word counts |
| `annual-figure-add --report-id --key --label --value [--source]` | Manual/finance figure |
| `annual-figure-update ID --value` | Correct (clears verification) |
| `annual-figure-verify ID --verified-by-staff-id [--on]` | Verify (not the preparer) |
| `annual-figure-list --report-id` | Figures |
| `annual-collect-figures ID` | Collect system figures for the period |
| `annual-pack ID` | Structured data pack |
| `annual-pack-write ID PATH [--format]` | Write pack Markdown/JSON (0600) |
| `report-annual [--as-of]` | Readiness and publication posture |

See `docs/involvement-recruitment-records-annual.md`.

## Equality, language access, supervision, funder packs

| Command | Purpose |
|---|---|
| `equality-profile-set --person-id [--consent-status] [--consent-on] [--age-band] [--gender] [--ethnicity] [--disability] [--religion] [--sexual-orientation] [--caring-responsibility]` | Record characteristics only with live consent |
| `equality-profile-withdraw ID [--on]` | Withdraw consent, erase characteristics |
| `equality-profile-show ID` | Show one profile (audit-logged) |
| `equality-profile-list [--consent-status]` | Consent metadata only, never characteristics |
| `equality-benchmark-set --dimension --category --population-share-bp [--source] [--effective-on]` | Population benchmark share |
| `equality-benchmark-list [--dimension]` | Benchmarks |
| `equality-action-create --dimension --title [--category] [--owner-staff-id] [--due-on]` | Equality action |
| `equality-action-transition ID --status [--evidence] [--on]` | Done needs evidence; dropped needs reason |
| `equality-action-list [--status] [--as-of]` | Actions with overdue flags |
| `report-equality [--small-cell-threshold]` | Suppressed aggregates vs benchmarks |
| `language-plan-create --title --period-start --period-end [--owner-staff-id] [--target-coverage-bp]` | Language access plan (draft) |
| `language-plan-transition ID --status [--review-note]` | Activate (needs provision, no overlap)/close (needs review note) |
| `language-plan-list [--status]` | Plans |
| `language-provision-add --plan-id --language [--channel] [--provider] [--capacity-sessions] [--status] [--review-on] [--cost-cents]` | Provision per language/channel |
| `language-provision-transition ID --status [--provider] [--review-on]` | Planned/in-place (provider)/gap/retired |
| `language-provision-list [--plan-id] [--language] [--status]` | Provisions |
| `language-material-add --title --language [--format] [--version] [--status] [--reviewed-on] [--review-due-on]` | Translated material (publish needs review date) |
| `language-material-transition ID --status [--reviewed-on] [--review-due-on]` | Publish/under-review/withdraw |
| `language-material-list [--language] [--status] [--as-of]` | Materials with review-overdue flags |
| `language-request-log --language [--context] [--requested-on] [--intake-id] [--note]` | Log language support request |
| `language-request-transition ID --status [--on]` | Fulfilled/unmet/cancelled |
| `language-request-list [--language] [--status] [--as-of]` | Requests with wait days |
| `report-language [--as-of]` | Demand vs cover, gaps, coverage, fulfilment |
| `supervision-arrangement-create --supervisee-staff-id --supervisor-staff-id [--cadence-days] [--focus] [--starts-on]` | Arrangement (supervisor role, one active) |
| `supervision-arrangement-transition ID --status [--on]` | Pause/resume/end (no open actions) |
| `supervision-arrangement-list [--status]` | Arrangements with names |
| `supervision-session-schedule --arrangement-id --scheduled-on [--mode]` | Schedule session (one per day) |
| `supervision-session-transition ID --status [--held-on] [--duration-minutes] [--matters-reviewed] [--wellbeing-discussed] [--summary] [--cancel-reason]` | Held needs duration; cancelled needs reason |
| `supervision-session-list [--arrangement-id] [--status]` | Sessions |
| `supervision-action-add --session-id --title [--owner-staff-id] [--due-on]` | Action from a held session |
| `supervision-action-transition ID --status [--evidence] [--on] [--due-on]` | Done needs evidence; defer needs new due date |
| `supervision-action-list [--status] [--as-of]` | Actions with overdue flags |
| `report-supervision [--as-of]` | Overdue, unsupervised, load, compliance |
| `funder-pack-create --grant-id --title --period-start --period-end [--due-on] [--prepared-by-staff-id] [--no-defaults]` | Reporting pack with default requirements |
| `funder-pack-transition ID --status [--on] [--submitted-ref] [--feedback]` | Review/submit (readiness gate)/accept (no open queries)/return (feedback) |
| `funder-pack-list [--grant-id] [--status] [--as-of]` | Packs with readiness/overdue/late flags |
| `funder-pack-show ID` | Pack with requirements, figures, queries |
| `funder-pack-render ID [--path]` | Markdown pack (0600 file with path) |
| `funder-requirement-add --pack-id --title [--kind] [--optional]` | Add requirement |
| `funder-requirement-transition ID --status [--evidence-ref] [--waived-reason]` | Ready needs evidence; waived needs reason |
| `funder-requirement-list [--pack-id]` | Requirements |
| `funder-figure-set --pack-id --key --label --value [--unit]` | Manual figure (edit clears verification) |
| `funder-figure-collect ID` | Collect system figures (verified never overwritten) |
| `funder-figure-verify ID --verified-by-staff-id [--on]` | Verify (not the preparer) |
| `funder-figure-list [--pack-id]` | Figures |
| `funder-query-add --pack-id --question [--raised-on] [--due-on]` | Funder follow-up query |
| `funder-query-transition ID --status [--response] [--on]` | Responded needs response; close/reopen |
| `funder-query-list [--pack-id] [--status] [--as-of]` | Queries with overdue flags |
| `report-funder-packs [--as-of]` | Readiness, overdue packs, open queries |

See `docs/equality-language-supervision-funder.md`.

## Education, pathways, journey, accreditation

| Command | Purpose |
|---|---|
| `education-module-create --title [--topic] [--audience] [--learning-outcomes] [--materials-ref] [--version] [--review-due-on]` | Education module (general information) |
| `education-module-transition ID --status [--on]` | Activate (outcomes + review date)/retire module |
| `education-module-review ID --review-due-on [--on]` | Record material review |
| `education-module-list [--status]` | Modules |
| `education-session-create --title --starts-at --ends-at [--module-id] [--topic] [--audience] [--language] [--mode] [--location-id] [--location-text] [--facilitator-staff-id] [--partner-id] [--capacity] [--accessibility-notes]` | Schedule education session |
| `education-session-series --title --first-starts-at --duration-minutes --occurrences [--interval-days] [session options]` | Recurring series (atomic) |
| `education-session-transition ID --status [--on] [--actual-attendance] [--cancel-reason]` | Confirm (active reviewed module)/deliver/cancel |
| `education-session-list [--status] [--topic]` | Sessions with booked/waitlisted counts |
| `education-register --session-id [--person-id] [--display-name] [--contact-channel] [--registered-on] [--confidence-before]` | Register (waitlists at capacity) |
| `education-registration-resolve ID --status [--confidence-after] [--satisfaction] [--follow-up-needed] [--note]` | Attended/no-show/cancelled (promotes waitlist) |
| `education-registration-list --session-id` | Registrations |
| `report-education [--as-of]` | Reach, attendance, confidence, review overdue |
| `pathway-create --name [--issue-area] [--entry-point] [--description] [--owner-staff-id] [--target-days] [--review-on]` | Referral pathway map |
| `pathway-clone ID --name` | Clone pathway with steps as draft |
| `pathway-step-add --pathway-id --title [--step-kind] [--position] [--partner-id] [--responsible] [--expected-days] [--eligibility-note] [--handoff-method] [--required-documents]` | Ordered pathway step |
| `pathway-step-remove ID` | Remove step (non-active pathway) |
| `pathway-readiness ID` | Activation blockers |
| `pathway-transition ID --status [--on] [--review-on]` | Activate (readiness gate)/pause/retire |
| `pathway-review ID --review-on [--on]` | Record pathway review |
| `pathway-list [--status] [--issue-area]` | Pathways with step/use counts |
| `pathway-use-start --pathway-id [--referral-id] [--intake-id] [--started-on]` | Track referral/intake on pathway |
| `pathway-use-advance ID [--to-position] [--status] [--on] [--outcome] [--deviation-reason]` | Advance/complete/abandon (deviations recorded) |
| `pathway-use-list [--pathway-id] [--status]` | Pathway uses |
| `report-pathways [--as-of]` | Coverage gaps, timeliness, deviations |
| `journey-map-create --name [--persona] [--issue-area] [--owner-staff-id] [--review-on] [--seed-default-stages]` | Client journey map |
| `journey-map-clone ID --name` | Clone map with stages as draft |
| `journey-stage-add --map-id --name [--position] [--channel] [--target-days] [--owner-role] [--success-criteria] [--friction-risks]` | Journey stage |
| `journey-map-transition ID --status [--on] [--review-on]` | Activate (3+ gapless stages, owner)/retire |
| `journey-map-list [--status]` | Journey maps |
| `journey-map-show ID` | Map with stages and pain points |
| `journey-touchpoint-record --person-id --occurred-on [--intake-id] [--matter-id] [--stage-id] [--stage-name] [--channel] [--wait-days] [--friction-score] [--outcome] [--note]` | Record touchpoint (no case substance) |
| `journey-person ID` | One person's journey timeline |
| `journey-pain-create --map-id --title [--stage-id] [--severity] [--evidence-count] [--owner-staff-id] [--due-on]` | Pain point (high/critical need owner) |
| `journey-pain-transition ID --status [--resolution] [--evidence]` | Resolve needs resolution + evidence |
| `journey-pain-list [--status] [--map-id]` | Pain points |
| `report-journey [--as-of]` | Waits/friction by stage, derived durations |
| `accreditation-framework-create --name [--body] [--version] [--valid-from] [--valid-until] [--description]` | Accreditation framework |
| `accreditation-criterion-add --framework-id --code --title [--category] [--mandatory] [--weight] [--evidence-guidance]` | Criterion |
| `accreditation-criterion-list --framework-id [--category]` | Criteria |
| `accreditation-criteria-seed ID` | Seed starter criteria (idempotent) |
| `accreditation-framework-transition ID --status` | Activate (needs criteria)/retire |
| `accreditation-framework-list [--status]` | Frameworks |
| `accreditation-cycle-create --framework-id --title [--lead-staff-id] [--target-on]` | Cycle with pending assessments |
| `accreditation-cycle-readiness ID --partial-credit-percent` | Weighted readiness (clinic partial credit) and blockers |
| `accreditation-assess ID --result [--evidence-ref] [--assessed-by-staff-id] [--on] [--note]` | Self-assess (evidence for met/partial) |
| `accreditation-verify ID --verified-by-staff-id [--on]` | Verify (not the assessor) |
| `accreditation-action-create --cycle-id --title [--assessment-id] [--owner-staff-id] [--due-on]` | Corrective action |
| `accreditation-action-transition ID --status [--evidence] [--on]` | Done needs evidence |
| `accreditation-action-list [--status]` | Corrective actions |
| `accreditation-visit-schedule --cycle-id --visit-on [--assessor-name] [--mode]` | Assessor visit |
| `accreditation-visit-resolve ID --status [--outcome] [--report-ref]` | Complete (outcome)/cancel visit |
| `accreditation-cycle-transition ID --status [--on] [--expires-on] [--decision-note]` | Progress/submit (mandatory gate)/award/conditional/refuse/expire |
| `accreditation-cycle-list [--status]` | Cycles |
| `report-accreditation --partial-credit-percent [--as-of]` | Readiness, overdue actions, expiry |

See `docs/education-pathways-journey-accreditation.md`.

| `probono-member-add --name --issue-areas [--firm] [--contact] [--languages] [--capacity] [--joined-on] [--exclusions] [--note]` | Add pro bono panel member |
| `probono-member-list [--status]` | Panel members with load and acceptance rate |
| `probono-member-transition ID --status [--on]` | Pause/reactivate/left (left blocked with open placements) |
| `probono-match --matter-id` | Explainable match shortlist with blockers |
| `probono-offer --member-id --matter-id [--offered-on] [--note]` | Offer a matter to a panel member |
| `probono-placement-resolve ID --status [--on] [--hours-minutes] [--decline-reason] [--note]` | Accept/decline (reason)/complete/withdraw |
| `probono-placement-list [--member-id] [--matter-id] [--status]` | Pro bono placements |
| `report-probono [--as-of] --stale-offer-days` | Capacity, stale offers against the clinic target, coverage gaps |
| `limitation-add --matter-id --label --key-date --warning-days [--source-note] [--owner-staff-id]` | Diary a staff-entered key date; warning offsets are the clinic's own choice |
| `limitation-list [--matter-id] [--status] [--owner-staff-id] [--as-of]` | Diary entries with bands |
| `limitation-acknowledge ID [--staff-id] [--on] [--note]` | Record a diary check |
| `limitation-resolve ID --status --close-note [--on]` | Mark actioned/closed |
| `limitation-supersede ID --key-date --source-note [--label] [--warning-days]` | Corrected date, chain kept |
| `report-limitation [--as-of]` | Bands, unacknowledged, escalated |
| `complaint-add --summary [--received-on] [--person-id] [--matter-id] [--category] [--channel] [--severity] --ack-target-days --response-target-days [--handler-staff-id]` | Record a service complaint |
| `complaint-assign ID --handler-staff-id` | Assign independent handler |
| `complaint-transition ID --status [--on] [--response-summary] [--outcome]` | Acknowledge/investigate/respond/escalate/close |
| `complaint-action-add --complaint-id --title [--owner-staff-id] [--due-on]` | Learning action |
| `complaint-action-resolve ID --status [--evidence] [--on]` | Progress/complete (evidence)/drop |
| `complaint-list [--status] [--as-of]` | Complaints with target posture |
| `report-complaints [--as-of]` | Targets, outcomes, medians, learning actions |
| `milestone-add --grant-id --title [--kind] [--due-on] [--owner-staff-id] [--weight] [--depends-on-id] [--note]` | Grant milestone |
| `milestone-start ID` | Start pending/missed milestone |
| `milestone-submit ID --evidence-ref [--submitted-by-staff-id] [--on]` | Submit with evidence (dependency gate) |
| `milestone-verify ID --verified-by-staff-id [--on]` | Independent verification |
| `milestone-waive ID --reason` | Waive with recorded reason |
| `milestone-missed ID [--as-of]` | Mark past-due milestone missed |
| `milestone-list [--grant-id] [--status] [--as-of]` | Grant milestones |
| `milestone-progress --grant-id [--as-of]` | Weighted completion for one grant |
| `report-milestones [--as-of]` | Overdue, blocked, upcoming milestones |

See `docs/probono-limitation-complaints-milestones.md`.

| `absence-request --staff-id --starts-on --ends-on [--kind] [--cover-staff-id] [--note]` | Request staff absence (overlap refused) |
| `absence-decide ID --decision --approver-staff-id [--on] [--cover-staff-id] [--cover-required-days] [--decision-note]` | Approve/decline (supervisor/coordinator, never self; approval requires the clinic's cover threshold) |
| `absence-transition ID --status [--on]` | Cancel, or complete after end with handover resolved |
| `absence-list [--staff-id] [--status] [--as-of]` | Absences with phase and cover impact |
| `handover-add --absence-id --title [--matter-id] [--due-on]` | Handover checklist item |
| `handover-resolve ID --status --evidence [--on]` | Complete/waive with evidence |
| `report-absence [--as-of]` | Currently away, upcoming, uncovered, overdue handover |
| `correspondence-add --direction --counterparty --subject [--item-on] [--channel] [--reference] [--matter-id] [--person-id] [--assigned-staff-id] [--response-due-on] [--confidentiality]` | Log inbound/outbound item (unique reference) |
| `correspondence-assign ID --assigned-staff-id` | Assign handling owner |
| `correspondence-transition ID --status [--on] [--response-note] [--response-due-on]` | Assigned/awaiting/responded/closed/filed per direction |
| `correspondence-list [--direction] [--status] [--matter-id] [--assigned-staff-id] [--as-of]` | Correspondence items with overdue flags |
| `report-correspondence [--as-of]` | Overdue responses, unassigned inbound, median response |
| `policy-add --code --title [--category] [--version-label] [--owner-staff-id] [--summary]` | Draft policy version |
| `policy-submit ID` | Submit draft for review (owner required) |
| `policy-approve ID --approved-by-staff-id --review-due-on [--effective-on] [--on]` | Approve (never owner); supersedes prior active version |
| `policy-retire ID --reason [--on]` | Retire with recorded reason |
| `policy-review ID --review-due-on [--on]` | Record completed review, next due date |
| `policy-acknowledge ID --staff-id [--on]` | Staff acknowledgement of active policy |
| `policy-list [--status] [--category] [--as-of]` | Policies with acknowledgement coverage |
| `report-policies [--as-of]` | Review overdue/due soon, acknowledgement gaps |
| `supplier-add --name [--category] [--contact] [--note]` | Add supplier (unique normalised name) |
| `supplier-transition ID --status` | Pause/reactivate/end (end blocked by open orders/contracts) |
| `supplier-list [--status] [--category]` | Suppliers with open orders and paid totals |
| `contract-add --supplier-id --title --starts-on --ends-on [--notice-days] [--annual-value-cents] [--auto-renew] [--owner-staff-id] [--note]` | Supplier contract; notice deadline derived |
| `contract-transition ID --status [--on] [--note]` | Activate/give notice (late needs note)/end |
| `contract-list [--supplier-id] [--status] [--as-of]` | Contracts with notice posture |
| `purchase-order-add --supplier-id --title --amount-cents --requested-by-staff-id [--category] [--contract-id] [--note]` | Draft purchase order |
| `purchase-order-approve ID --approved-by-staff-id [--on]` | Approve (never the requester) |
| `purchase-order-transition ID --status [--on]` | Received, or cancel with no live invoices |
| `purchase-order-list [--supplier-id] [--status]` | Orders with invoiced/paid/remaining |
| `invoice-add --purchase-order-id --invoice-ref --amount-cents [--received-on] [--due-on] [--variance-note]` | Invoice matched to order (variance note over value); a negative amount is a dated credit note correcting a paid invoice by the difference only, variance note required, capped at what was paid |
| `invoice-transition ID --status [--approved-by-staff-id] [--on] [--dispute-note]` | Approve (not requester)/pay/dispute/return |
| `invoice-list [--status] [--as-of]` | Supplier invoices with overdue flags |
| `report-procurement [--as-of]` | Notice posture, commitments, unpaid/overdue invoices, spend by category |

See `docs/absence-correspondence-policies-procurement.md`.

| `cpd-requirement-add --role --title --starts-on --ends-on --required-minutes [--owner-staff-id] [--note]` | CPD requirement for a role/period (no overlap) |
| `cpd-requirement-retire ID --reason` | Retire a CPD requirement |
| `cpd-requirement-list [--role] [--status] [--as-of]` | Requirements with per-staff progress |
| `cpd-activity-log --staff-id --title --occurred-on --minutes [--category] [--provider] [--evidence-ref] [--requirement-id]` | Log development activity (linked counts only) |
| `cpd-activity-decide ID --decision --verified-by-staff-id [--on] [--note]` | Verify (evidence, never self)/reject (note) |
| `cpd-activity-list [--staff-id] [--status] [--requirement-id]` | CPD activities |
| `cpd-goal-add --staff-id --title --due-on [--supervisor-staff-id] [--description]` | Development goal |
| `cpd-goal-resolve ID --status [--evidence] [--on]` | Achieved/missed/dropped (evidence where required) |
| `cpd-goal-list [--staff-id] [--status] [--as-of]` | Development goals with overdue flags |
| `report-cpd [--as-of]` | Compliance, pending verification, overdue goals |
| `asset-add --tag --name [--category] [--serial] [--location] [--custodian-staff-id] [--condition] [--acquired-on] [--purchase-cents] [--warranty-until] [--service-due-on] [--note]` | Register equipment asset (unique tag) |
| `asset-assign ID --staff-id [--on] [--location]` | Assign in-stock asset to staff |
| `asset-return ID [--on] [--condition] [--location] [--note]` | Return asset to stock |
| `asset-transition ID --status [--on] [--note] [--approved-by-staff-id] [--service-due-on]` | Repair/lost/found/dispose (disposal approved, never custodian) |
| `asset-service ID [--on] [--next-service-due-on] [--note]` | Record servicing and next due date |
| `asset-list [--status] [--category] [--custodian-staff-id] [--as-of]` | Assets with service/warranty flags |
| `asset-audit-create --title --lead-staff-id --due-on [--started-on]` | Stocktake over all live assets |
| `asset-audit-check ID --result [--on] [--note]` | Seen/missing/damaged (damaged needs note) |
| `asset-audit-resolve ID --status [--on] [--note]` | Complete (all checked) or cancel stocktake |
| `asset-audit-list [--status] [--as-of]` | Stocktakes with discrepancies |
| `report-assets [--as-of]` | Custody, servicing, warranty, stocktake posture |
| `data-request-add --kind --requester-name [--received-on] [--person-id] [--assigned-staff-id] [--reference] [--due-days]` | Rights request; due date derived |
| `data-request-assign ID --assigned-staff-id` | Assign data request |
| `data-request-verify-identity ID --method [--on]` | Record identity verification |
| `data-request-extend ID --extension-days --reason [--on]` | Extend before deadline (60-day cap) |
| `data-request-transition ID --status [--on] [--outcome-note]` | Identity pending/in progress/complete (identity gate)/refuse/withdraw |
| `data-request-list [--status] [--kind] [--assigned-staff-id] [--as-of]` | Data requests with deadline posture |
| `data-breach-add --summary [--discovered-on] [--category] [--severity] [--occurred-on] [--affected-count] [--owner-staff-id] [--reference]` | Log breach; regulator deadline derived |
| `data-breach-transition ID --status [--on] [--note] [--regulator-notified-on] [--subjects-notified-on] [--root-cause]` | Contain/investigate/notify/close (closure gates) |
| `data-breach-action-add --breach-id --title --due-on [--owner-staff-id]` | Breach follow-up action |
| `data-breach-action-resolve ID --status [--evidence] [--on]` | Done/dropped with evidence |
| `data-breach-list [--status] [--severity] [--as-of]` | Breaches, metadata only (no summaries) |
| `report-data-protection [--as-of]` | Request deadlines, breach notification posture |
| `insurance-policy-add --insurer --policy-ref --cover-type --starts-on --ends-on [--premium-cents] [--excess-cents] [--coverage-cents] [--renewal-notice-days] [--owner-staff-id] [--note]` | Draft insurance policy |
| `insurance-policy-renew ID --policy-ref --starts-on --ends-on [--premium-cents] [--insurer] [--note]` | Renewal draft inheriting cover terms |
| `insurance-policy-transition ID --status [--on] [--note]` | Activate (overlap refused, supersede)/lapse/cancel |
| `insurance-policy-list [--status] [--cover-type] [--as-of]` | Policies with renewal posture |
| `insurance-claim-add --policy-id --claim-ref --title --incident-on --amount-claimed-cents [--reported-on] [--handler-staff-id] [--note]` | Claim (incident inside policy period) |
| `insurance-claim-transition ID --status [--on] [--decision-note] [--amount-settled-cents]` | Review/approve/decline/settle (within coverage)/withdraw |
| `insurance-claim-list [--status] [--policy-id] [--as-of]` | Insurance claims with excess/stale flags |
| `report-insurance [--as-of]` | Coverage gaps, renewals, claim posture |

See `docs/cpd-assets-data-insurance.md`.

| `appeal-add --code --title --starts-on --ends-on [--target-cents] [--restricted] [--owner-staff-id] [--note]` | Draft fundraising appeal (unique code) |
| `appeal-transition ID --status [--on] [--note]` | Activate/close (pending blocked)/cancel appeal |
| `appeal-list [--status] [--as-of]` | Appeals with target progress |
| `donor-add --name [--kind] [--contact] [--consent-to-contact] [--anonymous] [--note]` | Add donor (deduplicated name) |
| `donor-transition ID --status [--note]` | Active/do-not-contact (contact dropped)/archive donor |
| `donor-merge --source-id --target-id [--note]` | Merge duplicate donor; consent never widened |
| `donor-list [--status] [--kind]` | Donors with giving totals |
| `donation-record --amount-cents [--received-on] [--donor-id] [--appeal-id] [--pledge-id] [--reference] [--method] [--restriction] [--gift-aid-declared] [--status] [--note]` | Record donation (anonymous without donor) |
| `donation-transition ID --status [--on] [--reason]` | Receive/refund/fail (reason for refund/fail) |
| `donation-thank ID [--on]` | Record donor thanked |
| `donation-list [--status] [--appeal-id] [--donor-id] [--as-of] [--thank-target-days]` | Donations with thanking posture (target is the clinic's choice) |
| `pledge-add --donor-id --amount-cents [--frequency] [--starts-on] [--appeal-id] [--instalments-total] [--note]` | Recurring donation pledge |
| `pledge-transition ID --status [--note]` | Pause/resume/cancel pledge |
| `pledge-list [--status] [--donor-id] [--as-of]` | Pledges with overdue flags |
| `report-donations --thank-target-days [--as-of]` | Appeal progress, restrictions, pledges, thanking (target is the clinic's choice) |
| `timesheet-create --staff-id --week-start-on --max-week-minutes [--contracted-minutes]` | Weekly timesheet (Monday start, unique) |
| `timesheet-entry-add --timesheet-id --work-date --minutes --max-day-minutes --max-week-minutes [--category] [--matter-id] [--note]` | Time entry (day/week caps) |
| `timesheet-entry-remove ID` | Remove entry from editable sheet |
| `timesheet-copy-week --timesheet-id --source-timesheet-id --max-day-minutes --max-week-minutes` | Copy a week's entries into an empty sheet |
| `timesheet-submit ID [--on]` | Submit timesheet (non-empty) |
| `timesheet-decide ID --decision --decided-by-staff-id [--on] [--note]` | Approve/reject (supervisor, never self) |
| `timesheet-lock ID [--on]` | Lock approved sheet for payroll |
| `timesheet-list [--staff-id] [--status] [--week-start-on]` | Timesheets with totals/overtime |
| `report-timesheets [--week-start-on] [--as-of]` | Missing/awaiting/approved sheets for a week |
| `disbursement-request --matter-id --description --amount-cents --requested-by-staff-id [--category] [--payee] [--incurred-on] [--recovery-due-on] [--note]` | Request matter disbursement |
| `disbursement-decide ID --decision --decided-by-staff-id [--on] [--note]` | Approve/reject (never requester; supervisor over threshold) |
| `disbursement-pay ID [--on]` | Pay approved disbursement |
| `disbursement-recovery ID --amount-cents [--on] [--note]` | Record recovery (partial or full) |
| `disbursement-write-off ID --approved-by-staff-id --reason [--on]` | Write off (supervisor, not requester) |
| `disbursement-list [--status] [--matter-id] [--category] [--as-of]` | Disbursements with recovery posture |
| `expense-claim-submit --person-id --description --amount-cents [--category] [--matter-id] [--expense-on] [--receipt-ref] [--note]` | Client expense claim (receipt over threshold) |
| `expense-claim-decide ID --decision --decided-by-staff-id [--on] [--note]` | Approve/reject expense claim |
| `expense-claim-pay ID [--on]` | Pay approved expense claim |
| `expense-claim-list [--status] [--person-id] [--matter-id] [--as-of]` | Client expense claims |
| `matter-costs --matter-id [--as-of]` | Paid disbursements, client expenses and staff travel in `total_paid_cents`, with pending claims separate |
| `report-disbursements [--as-of]` | Commitments, recovery, expense posture |
| `it-system-add --name [--vendor] [--category] [--owner-staff-id] [--criticality] [--licence-seats] [--licence-renewal-on] [--annual-cost-cents] [--review-interval-days] [--note]` | Register IT system (critical needs owner) |
| `it-system-transition ID --status [--on] [--note]` | Retiring/retired (grants/reviews block)/active |
| `it-system-renew ID --licence-renewal-on [--licence-seats] [--annual-cost-cents]` | Renew licence (seats not below live grants) |
| `it-system-list [--status] [--category] [--as-of] [--renewal-window-days]` | Systems with seat/renewal/review posture (window is the clinic's own; omitted = due-soon not assessed) |
| `access-grant --system-id --staff-id [--access-level] [--granted-on] [--granted-by-staff-id] [--expires-on] [--note]` | Grant access (seat cap; admin needs supervisor grantor) |
| `access-revoke ID --reason [--on]` | Revoke access grant |
| `access-expire [--as-of]` | Expire grants past expiry date |
| `access-deprovision --staff-id --reason [--on]` | Revoke every live grant a staff member holds |
| `access-list [--system-id] [--staff-id] [--status] [--as-of]` | Access grants with expiry posture |
| `access-review-create --system-id --reviewer-staff-id --due-on` | Open access review (reviewer is not owner) |
| `access-review-decide ID --decision [--on] [--note]` | Keep/revoke review item (revoke needs note) |
| `access-review-resolve ID --status [--on] [--note]` | Complete (applies revocations)/cancel review |
| `access-review-list [--system-id] [--status] [--as-of]` | Access reviews with pending items |
| `report-it-access --renewal-window-days [--as-of]` | Systems, seats, renewals, reviews, grants (window is the clinic's own) |

See `docs/donations-timesheets-disbursements-it.md`.

## Rota, onboarding, safety, backups (round 15)

| Command | Purpose |
|---|---|
| `rota-period-add --code --title --starts-on --ends-on --max-period-days [--team] [--required-per-day] [--note]` | Draft duty rota period |
| `rota-period-transition ID --status [--on] [--note]` | Publish (full cover)/close/cancel rota |
| `rota-period-clone ID --code --starts-on --max-period-days --max-shift-minutes [--title]` | Clone rota shifts to new dates (draft) |
| `rota-period-list [--status] [--team]` | Rota periods with coverage gaps |
| `rota-shift-add --period-id --staff-id --shift-date --start-minute --end-minute --max-shift-minutes [--kind] [--note]` | Shift (overlap/rest checked) |
| `rota-shift-cancel ID [--reason]` | Cancel shift (reason if published) |
| `rota-shift-list [--period-id] [--staff-id] [--status] [--as-of]` | Rota shifts |
| `rota-swap-request --shift-id --to-staff-id [--reason]` | Request shift swap (published rota) |
| `rota-swap-decide ID --decision --decided-by-staff-id [--on] [--note]` | Approve/reject swap (supervisor, never a party) |
| `rota-swap-cancel ID` | Cancel pending swap |
| `report-rota [--as-of]` | Coverage, gaps, stale drafts, pending swaps |
| `onboarding-start --staff-id --start-on --probation-ends-on [--buddy-staff-id] [--manager-staff-id] [--note]` | Start onboarding (template checklist) |
| `onboarding-task-add --case-id --code --title --due-on [--category] [--optional]` | Custom onboarding task |
| `onboarding-task-complete ID --completed-by-staff-id [--on] [--evidence-note]` | Complete task (evidence if mandatory) |
| `onboarding-task-waive ID --waived-by-staff-id --reason` | Waive task (supervisor/coordinator) |
| `onboarding-review-schedule --case-id --kind --due-on --reviewer-staff-id` | Schedule probation review |
| `onboarding-reviews-auto --case-id --reviewer-staff-id` | Schedule standard day-30/60/final reviews |
| `onboarding-review-complete ID --outcome [--held-on] [--summary] [--new-probation-ends-on]` | Record review outcome/extension |
| `onboarding-complete ID [--on] [--outcome-note]` | Complete (tasks settled, final passed) |
| `onboarding-withdraw ID --reason [--on]` | Withdraw onboarding case |
| `onboarding-list [--status] [--as-of]` | Onboarding cases with task posture |
| `report-onboarding [--as-of]` | Overdue tasks/reviews, probation deadlines |
| `safety-incident-report --reference --description --occurred-on --reported-by-staff-id [--kind] [--severity] [--reported-on] [--premises-id] [--location-detail] [--external-report-required] [--note]` | Report safety incident/near miss |
| `safety-incident-assign ID --investigator-staff-id` | Assign investigator (never reporter) |
| `safety-external-report ID --reported-on` | Record flagged external report made |
| `safety-action-add --incident-id --title --owner-staff-id --due-on` | Corrective action |
| `safety-action-complete ID [--on] [--completion-note] [--cancel]` | Complete/cancel corrective action |
| `safety-incident-transition ID --status [--on] [--closure-note]` | Investigating/action plan/close incident |
| `safety-incident-list [--status] [--severity] [--as-of]` | Safety incidents |
| `report-safety --critical-triage-days N --high-triage-days N --medium-triage-days N --low-triage-days N [--as-of]` | Triage judged by the clinic's own per-severity targets, overdue actions, aggregates |
| `backup-job-add --system-id --code --name [--frequency] [--retention-days] [--encrypted] [--owner-staff-id] [--restore-test-interval-days] [--note]` | Backup job for an IT system |
| `backup-job-transition ID --status [--note]` | Pause/resume/retire backup job |
| `backup-run-record --job-id --started-on [--status] [--size-bytes] [--duration-minutes] [--checksum-ref] [--failure-reason] [--note]` | Record backup run |
| `backup-restore-test --job-id --tested-on --tester-staff-id [--status] [--run-id] [--duration-minutes] [--records-verified] [--note]` | Record restore test (not job owner) |
| `backup-job-list [--status] [--system-id] [--as-of] [--stale-after-days]` | Backup jobs; stale judged only by the clinic target, omitted means not assessed |
| `backup-run-list [--job-id] [--status]` | Backup runs |
| `backup-prune-report [--as-of]` | Runs past retention, reclaimable bytes (report only) |
| `report-backups [--as-of] --stale-after-days` | Stale against the clinic target, failing jobs, tests due, uncovered systems |

See `docs/rota-onboarding-safety-backups.md`.

| `room-add --premises-id --code --name [--capacity] [--step-free] [--hearing-loop] [--confidential] [--note]` | Bookable room at a premises |
| `room-transition ID --status [--note]` | Close (no future bookings)/reopen room |
| `room-list [--premises-id] [--status] [--as-of]` | Rooms with booking posture |
| `room-book --room-id --title --starts-at --ends-at --booked-by-staff-id --min-booking-minutes --max-booking-minutes [--kind] [--matter-id] [--attendees] [--note]` | Book room (clash/capacity checked; duration limits are the clinic's own) |
| `room-book-series --room-id --title --first-starts-at --first-ends-at --occurrences --booked-by-staff-id --min-booking-minutes --max-booking-minutes [--kind] [--attendees] [--interval-days] [--note]` | Repeating series, atomic |
| `room-booking-cancel ID --reason` | Cancel booking (frees slot) |
| `room-booking-resolve ID --outcome` | Completed/no-show |
| `room-booking-list [--room-id] [--staff-id] [--status] [--on]` | Room bookings |
| `room-available --starts-at --ends-at --min-booking-minutes --max-booking-minutes [--attendees] [--step-free] [--hearing-loop] [--confidential] [--premises-id]` | Free rooms, smallest sufficient first |
| `report-rooms [--as-of] [--days]` | Utilisation, no-shows, confidentiality flags |
| `appraisal-cycle-add --code --title --period-start --period-end --due-on [--note]` | Draft appraisal cycle |
| `appraisal-cycle-transition ID --status [--note]` | Open/close cycle (note if unfinished) |
| `appraisal-cycle-list [--status] [--as-of]` | Cycles with completion |
| `appraisal-schedule --cycle-id --staff-id --reviewer-staff-id [--note]` | Schedule appraisal (never self) |
| `appraisal-objective-add --appraisal-id --title [--measure] [--weight-pct]` | Objective (weights capped 100%) |
| `appraisal-objective-outcome ID --outcome [--progress-note]` | Record objective outcome |
| `appraisal-self-review ID [--on]` | Record self-review submission |
| `appraisal-hold ID --rating [--held-on] [--summary]` | Hold appraisal, record rating |
| `appraisal-complete ID` | Complete (objectives settled) |
| `appraisal-cancel ID --reason` | Cancel appraisal |
| `appraisal-carry-over --from-appraisal-id --to-appraisal-id` | Copy carried-over objectives |
| `appraisal-list [--cycle-id] [--staff-id] [--status]` | Appraisals with objectives |
| `report-appraisals [--as-of]` | Completion, overdue cycles, rating counts |
| `travel-claim-add --reference --staff-id --purpose --travelled-on [--destination] [--mode] [--distance-km] [--rate-cents-per-km] [--other-costs-cents] [--matter-id] [--note]` | Draft travel claim. Rate is integer minor units per kilometre, other costs use major units |
| `travel-claim-submit ID [--on]` | Submit draft claim |
| `travel-claim-decide ID --decision --approver-staff-id [--on] [--note]` | Approve/reject (never claimant) |
| `travel-claim-pay ID [--on]` | Record payment of approved claim |
| `travel-claim-withdraw ID [--reason]` | Withdraw draft/submitted claim |
| `travel-claim-list [--staff-id] [--status] [--as-of]` | Travel claims with aging |
| `travel-summary [--since] [--until]` | Approved/paid totals by month/staff/mode |
| `travel-stale-drafts [--as-of] [--days]` | Drafts never submitted |
| `report-travel --decision-target-days --payment-target-days [--as-of]` | Awaiting decision/payment, overdue against the clinic targets |
| `key-add --code --label [--kind] [--premises-id] [--note]` | Site key/fob/card register entry |
| `key-issue --key-id --staff-id [--issued-on] [--due-back-on] [--note]` | Issue available key |
| `key-return --key-id [--returned-on] [--condition] [--note]` | Record key return |
| `key-lost --key-id --note [--on]` | Report key lost (stays visible) |
| `key-found --key-id [--note]` | Record lost key found |
| `key-retire --key-id --note` | Retire key (not while issued) |
| `key-list [--status] [--premises-id] [--staff-id] [--as-of]` | Keys with holders |
| `key-audit --codes` | Reconcile physical count vs register |
| `report-keys [--as-of]` | Holders, overdue returns, lost keys |

See `docs/rooms-appraisals-travel-keys.md`.

| `petty-float-add --code --custodian-staff-id --limit-cents [--premises-id] [--opened-on] [--note]` | Petty cash float with named custodian |
| `petty-float-close ID [--on] [--note]` | Close empty, fully reconciled float |
| `petty-transaction --float-id --kind --amount-cents [--category] [--description] [--receipt-ref] [--replaces ID] [--separate]` | Top-up/spend/refund (balance derived) |
| `petty-transaction-correct ID --reason [--amount-cents] [--category] [--description]` | Correct a transaction from today |
| `petty-transaction-void ID --reason [--voided-on]` | Void a transaction |
| `petty-reconcile --float-id --counted-cents --counter-staff-id [--counted-on]` | Independent count (never custodian) |
| `petty-variance-resolve ID --resolution-note [--on]` | Resolve reconciliation variance |
| `petty-float-list [--status] [--as-of]` | Floats with derived balances |
| `report-petty --reconcile-stale-days [--as-of] [--days]` | Balances, spend, stale reconciliations (clinic target) |
| `supply-item-add --code --name [--category] [--unit] [--reorder-level] [--target-level]` | Consumables item |
| `supply-item-transition ID --status [--note]` | Discontinue (zero stock)/reactivate |
| `supply-movement --item-id --kind --quantity [--reason] [--reference]` | Receipt/issue/adjustment/write-off |
| `supply-count --item-id --counted-qty --counter-staff-id [--counted-on]` | Physical count vs derived stock |
| `supply-count-resolve ID --resolution-note [--on]` | Resolve count variance (adjusts stock) |
| `supply-item-list [--status] [--category] [--as-of]` | Items with stock posture |
| `report-supplies [--as-of]` | Reorder needs, out of stock, variances |
| `training-course-add --code --title --starts-on --ends-on [--provider] [--capacity] [--cost-cents]` | Draft external course |
| `training-course-transition ID --status [--note]` | Open/cancel/complete course |
| `training-book --course-id --staff-id [--booked-on]` | Book place (waitlists at capacity) |
| `training-booking-cancel ID --reason [--on]` | Cancel booking (promotes waitlist) |
| `training-attendance ID --outcome [--on]` | Mark attended/no-show |
| `training-course-list [--status] [--staff-id]` | Courses with booking posture |
| `report-training [--as-of]` | Fill rates, waitlists, no-shows, cost |
| `original-register --reference --kind --received-by-staff-id --storage-location [--matter-id] [--person-id] [--due-return-on]` | Register client's original held |
| `original-move ID --staff-id --storage-location [--on]` | Move held original |
| `original-return ID --staff-id --returned-to --identity-checked [--on]` | Return original (identity check) |
| `original-lost ID --staff-id --note [--on]` | Report original lost (supervisor) |
| `original-found ID --staff-id --storage-location [--on]` | Record lost original found |
| `original-list [--status] [--matter-id] [--person-id] [--as-of]` | Originals with custody events |
| `report-originals [--as-of]` | Held, overdue-return and lost originals |

See `docs/petty-supplies-training-originals.md`.

| `transport-batch-add --code --face-value-cents --quantity [--mode] [--supplier-id] [--purchased-on] [--expires-on]` | Voucher batch with derived stock |
| `transport-batch-close ID [--on] [--note]` | Close batch with no outstanding vouchers |
| `transport-issue --batch-id --person-id --issued-by-staff-id [--matter-id] [--issued-on] [--expires-on] [--reason]` | Issue voucher (reason never exports) |
| `transport-resolve ID --outcome [--on]` | Redeemed/expired/cancelled/lost |
| `transport-expire-sweep [--as-of]` | Expire outstanding vouchers past expiry |
| `transport-batch-list [--status] [--mode] [--as-of]` | Batches with derived stock |
| `transport-voucher-list [--status] [--person-id] [--batch-id] [--as-of]` | Issued vouchers |
| `report-transport [--as-of]` | Outstanding value, low stock, past-expiry |
| `lone-work-plan --staff-id --buddy-staff-id --location-detail --starts-at --expected-back-at --max-session-hours [--kind]` | Plan session with named buddy |
| `lone-work-start ID [--at]` | Start planned session |
| `lone-work-checkin ID [--at] [--expected-back-at --max-session-hours]` | Check in, optionally extend return |
| `lone-work-complete ID [--at]` | Back safe |
| `lone-work-cancel ID --reason [--at]` | Cancel planned session |
| `lone-work-escalate ID --by-staff-id [--at]` | Buddy/supervisor escalates overdue session |
| `lone-work-list [--status] [--staff-id] [--as-of]` | Sessions with overdue posture |
| `report-lone-work [--as-of]` | Active, overdue, unescalated sessions |
| `agency-add --code --name --languages [--modes] [--hourly-rate-cents] [--contact]` | Interpreter agency with coverage |
| `agency-transition ID --status [--note]` | Suspend/reactivate agency |
| `agency-booking-request --agency-id --language --requested-by-staff-id --starts-at --ends-at --max-booking-hours [--mode] [--person-id] [--matter-id]` | Request booking (whole-hour cost estimate) |
| `agency-booking-confirm ID --interpreter-name --confirmation-ref [--at]` | Confirm (overlap-checked) |
| `agency-booking-resolve ID --outcome [--at]` | Completed/cancelled/no-show |
| `agency-list [--status]` | Agencies with booking posture |
| `agency-booking-list [--status] [--agency-id] [--as-of]` | Agency bookings |
| `report-agency-interpreters [--as-of]` | Unconfirmed soon, past unresolved, cost |
| `waste-bin-add --code --location-detail --capacity-litres [--premises-id]` | Confidential-waste bin |
| `waste-bin-fill ID --fill-percent` | Record fill level |
| `waste-bin-retire ID [--note]` | Retire bin |
| `waste-collection-schedule --bin-id --scheduled-on [--supplier-id]` | Schedule collection |
| `waste-collection-record ID --outcome [--witnessed-by-staff-id] [--certificate-ref] [--weight-grams] [--on]` | Collected (witness + certificate) or missed |
| `waste-bin-list [--status] [--as-of] [--full-percent]` | Bins with fill posture against the clinic full percent |
| `waste-collection-list [--status] [--bin-id] [--as-of]` | Collections |
| `report-waste --full-percent [--as-of]` | Full bins against the clinic percent, overdue collections, weight |

See `docs/transport-lonework-agency-waste.md`.

| `translation-job-add --code --requested-by-staff-id --source-language --target-language --due-on [--document-kind] [--word-count] [--quoted-cost-cents] [--matter-id] [--person-id] [--supplier-id]` | Written translation job |
| `translation-job-start ID` | Mark job in progress |
| `translation-job-deliver ID [--on] [--actual-cost-cents]` | Record job delivered |
| `translation-job-check ID --checked-by-staff-id [--on]` | Check by second staff member |
| `translation-job-cancel ID --reason [--on]` | Cancel open job |
| `translation-job-list [--status] [--target-language] [--as-of]` | Translation jobs |
| `report-translation [--as-of]` | Overdue, awaiting check, cost by pair |
| `archive-box-add --code --sealed-on --retention-review-on [--contents-class] [--file-count] [--supplier-id] [--legal-hold]` | Seal archive box |
| `archive-box-hold ID [--legal-hold] [--release]` | Set/release legal hold |
| `archive-box-destroy ID --destruction-ref [--on]` | Destroy past review, no hold |
| `archive-retrieval-request --box-id --requested-by-staff-id --due-back-on [--requested-on]` | Request box back |
| `archive-retrieval-record ID --outcome [--on]` | Received/returned/cancelled |
| `archive-box-list [--status] [--as-of]` | Boxes with review posture |
| `archive-retrieval-list [--status] [--box-id] [--as-of]` | Archive retrievals |
| `report-archive [--as-of]` | Review due, eligible, overdue returns |
| `vehicle-add --code [--registration] [--seats] [--fuel-kind] [--odometer-km] [--service-due-on] [--inspection-due-on] [--insurance-due-on]` | Pool vehicle |
| `vehicle-transition ID --status [--note]` | Active/maintenance/retired |
| `vehicle-book --vehicle-id --driver-staff-id --starts-at --ends-at [--purpose-kind]` | Book vehicle (clash-checked) |
| `vehicle-booking-complete ID --start-odometer-km --end-odometer-km [--fuel-added-ml]` | Complete with odometer |
| `vehicle-booking-cancel ID --reason` | Cancel booking |
| `vehicle-defect-report --vehicle-id --reported-by-staff-id --severity --description [--reported-on]` | Report defect |
| `vehicle-defect-resolve ID --resolution-note [--on]` | Resolve defect |
| `vehicle-list [--status] [--as-of]` | Vehicles with bookable posture |
| `vehicle-booking-list [--status] [--vehicle-id]` | Vehicle bookings |
| `vehicle-defect-list [--status] [--vehicle-id]` | Vehicle defects |
| `report-vehicles [--as-of]` | Bookable, critical defects, distance |
| `adjustment-add --kind --detail [--person-id] [--staff-id] [--requested-on]` | Request adjustment (one subject) |
| `adjustment-decide ID --outcome [--review-on] [--on]` | Agree with review date, or decline |
| `adjustment-review ID --reviewed-by-staff-id --outcome [--next-review-on] [--on]` | Continue/change/end review |
| `adjustment-end ID --note [--on]` | End adjustment |
| `adjustment-list [--status] [--person-id] [--staff-id] [--as-of]` | Adjustments |
| `adjustment-review-list ID` | Reviews for one adjustment |
| `report-adjustments [--as-of]` | Awaiting decision, review overdue |

| `translation-job-extend ID --due-on --reason` | Extend open job due date |
| `archive-box-extend-retention ID --retention-review-on --note` | Extend retention review |
| `vehicle-service ID --service-due-on [--odometer-km] [--inspection-due-on] [--insurance-due-on]` | Record service |
| `adjustment-detail-update ID --detail [--note]` | Update agreed detail |

See `docs/translation-archive-vehicles-adjustments.md`.

| `visitor-sign-in --host-staff-id --visitor-name --badge-code [--signed-in-at] [--expected-out-at] [--purpose-kind] [--premises-id] [--escort-required]` | Sign visitor in |
| `visitor-sign-out ID [--at]` | Sign visitor out |
| `visitor-extend ID --expected-out-at --reason` | Extend expected departure |
| `visitor-list [--status] [--host-staff-id] [--as-of]` | Visitor visits |
| `report-visitors [--as-of]` | On-site rollcall, overstayed |
| `franking-top-up --topped-up-by-staff-id --amount-cents [--topped-up-on]` | Add franking credit |
| `mail-prepare --code --prepared-by-staff-id [--kind] [--service] [--postage-cents] [--expected-delivery-on]` | Prepare dispatch |
| `mail-send ID --sent-by-staff-id [--on] [--tracking-ref] [--proof-ref] [--postage-cents]` | Send dispatch |
| `mail-outcome ID --outcome [--on] [--reason]` | Delivered/returned/lost |
| `mail-cancel ID --reason` | Cancel prepared dispatch |
| `mail-list [--status] [--service] [--as-of]` | Mail dispatches |
| `report-post [--as-of]` | Delivery overdue, franking balance |
| `first-aid-add --code [--kind] [--premises-id] [--pads-expiry-on] [--battery-expiry-on] [--check-interval-days]` | Register equipment |
| `first-aid-check ID --checked-by-staff-id --outcome [--checked-on] [--missing-items] [--restocked]` | Record check |
| `first-aid-use ID --reported-by-staff-id [--used-on]` | Record use, restock required |
| `first-aid-retire ID --note` | Retire equipment |
| `first-aid-list [--status] [--kind] [--as-of]` | Equipment with ready posture |
| `first-aid-check-list ID` | Checks for one item |
| `report-first-aid [--as-of]` | Overdue checks, premises coverage |
| `meter-add --code [--utility] [--unit] [--premises-id] [--dial-digits] [--tariff-cents-per-unit] [--standing-charge-cents-per-day]` | Register meter |
| `meter-retire ID --note` | Retire meter |
| `meter-reading ID --recorded-by-staff-id --reading-value [--read-on] [--source]` | Record reading |
| `meter-reading-list ID` | Readings for one meter |
| `utility-bill-add ID --period-start --period-end [--billed-units] [--billed-cost-cents] [--estimated] [--due-on]` | Record bill |
| `utility-bill-outcome ID --outcome [--on] [--note]` | Paid or disputed |
| `meter-list [--status] [--utility]` | Meters with latest usage |
| `utility-bill-list [--status] [--meter-id] [--as-of]` | Bills with derived variance |
| `report-utilities [--as-of]` | Usage, overdue bills, variance |

See `docs/visitors-post-firstaid-utilities.md`.

| `fire-equipment-add --code [--kind] [--premises-id] [--service-due-on] [--check-interval-days]` | Register fire equipment |
| `fire-check ID --checked-by-staff-id --outcome [--checked-on] [--fault-detail] [--remedied]` | Record fire check |
| `fire-equipment-retire ID --note` | Retire fire equipment |
| `fire-equipment-list [--status] [--kind] [--as-of]` | Fire equipment with ready posture |
| `fire-check-list ID` | Checks for one fire item |
| `fire-drill-record --conducted-by-staff-id [--held-on] [--evacuation-seconds] [--participants] [--outcome] [--issues] [--follow-up-due-on]` | Record evacuation drill |
| `fire-drill-close ID --closed-by-staff-id --note [--closed-on]` | Close drill follow-up |
| `fire-drill-list [--status] [--premises-id]` | Evacuation drills |
| `report-fire [--as-of] [--drill-interval-days]` | Overdue checks, service, drills |
| `cleaning-schedule-add --code --starts-on [--frequency] [--weekday] [--premises-id] [--supplier-id]` | Add cleaning schedule |
| `cleaning-schedule-status ID --status` | Pause/resume/end schedule |
| `cleaning-schedule-list [--status] [--premises-id]` | Cleaning schedules |
| `cleaning-visit-schedule ID --scheduled-on` | Schedule cleaning visit |
| `cleaning-visit-outcome ID --outcome [--actual-minutes] [--quality] [--issue-detail]` | Completed/missed/cancelled |
| `cleaning-visit-list [--status] [--schedule-id]` | Cleaning visits |
| `cleaning-issue-report --reported-by-staff-id --detail [--category] [--severity] [--schedule-id]` | Report cleaning issue |
| `cleaning-issue-resolve ID --resolved-by-staff-id --resolution` | Resolve cleaning issue |
| `cleaning-issue-list [--status] [--severity]` | Cleaning issues |
| `report-cleaning [--as-of]` | Completion, quality, open issues |
| `helpdesk-ticket-add --code --reported-by-staff-id --subject --category --priority --opened-on --due-on [--assignee-staff-id]` | Raise helpdesk ticket; category, priority and due date are the clinic's own choices, never assumed or invented |
| `helpdesk-assign ID --assignee-staff-id` | Assign ticket |
| `helpdesk-status ID --status [--on] [--resolution]` | Move ticket lifecycle |
| `helpdesk-escalate ID --priority --due-on [--on]` | Raise priority to the clinic's tightened due date (never later than the current one) |
| `helpdesk-update ID --author-staff-id --body [--kind]` | Append ticket update |
| `helpdesk-list [--status] [--priority] [--assignee-staff-id] [--as-of]` | Helpdesk tickets |
| `helpdesk-update-list ID` | Updates for one ticket |
| `report-helpdesk [--as-of]` | Overdue, unassigned, SLA posture |
| `ppe-item-add --code [--kind] [--size] [--stock-quantity] [--reorder-level] [--expiry-on]` | Register PPE stock |
| `ppe-restock ID --quantity [--expiry-on]` | Add PPE stock |
| `ppe-item-retire ID --note` | Retire PPE item |
| `ppe-issue ID --staff-id [--quantity] [--issued-on]` | Issue PPE to staff |
| `ppe-return ID --quantity [--returned-on] [--condition]` | Return issued PPE |
| `ppe-write-off ID --note [--on]` | Write off outstanding PPE |
| `ppe-list [--status] [--kind] [--as-of]` | PPE with derived availability |
| `ppe-issue-list [--item-id] [--staff-id] [--outstanding-only]` | PPE issues |
| `report-ppe [--as-of] [--expiry-within-days]` | Reorder, expiry, outstanding |

See `docs/fire-cleaning-helpdesk-ppe.md`.

| `pat-appliance-add --code [--kind] [--premises-id] [--test-interval-days] [--last-tested-on]` | Register PAT appliance |
| `pat-test ID --tested-by-staff-id --outcome [--tested-on] [--fault-detail] [--remedied]` | Record appliance test |
| `pat-appliance-retire ID --note` | Retire appliance |
| `pat-list [--status] [--kind] [--as-of]` | Appliances with derived due dates |
| `pat-test-list ID` | Tests for one appliance |
| `report-pat [--as-of] [--due-within-days]` | Overdue, out of service, due soon |
| `reminder-add --appointment-id --scheduled-on --channel --language --consent-basis` | Schedule appointment reminder; channel, language and consent basis are clinic choices |
| `reminder-attempt ID --attempted-by-staff-id --outcome --max-attempts [--attempted-on]` | Record reminder attempt; max attempts is the clinic choice |
| `reminder-confirm ID [--confirmed-on]` | Confirm a sent reminder |
| `reminder-cancel ID --note` | Cancel reminder with a note |
| `reminder-list [--status] [--channel] [--appointment-id]` | Reminders with attempt counts |
| `reminder-attempt-list ID` | Attempts for one reminder |
| `report-reminders [--as-of]` | Overdue, unconfirmed, failed, delivery rates |
| `parking-bay-add --code [--kind] [--premises-id]` | Register parking bay |
| `parking-bay-status ID --status [--note]` | Bay active/out of service |
| `parking-bay-list [--status] [--kind]` | Parking bays |
| `parking-permit-add ID --starts-on --ends-on [--holder-kind] [--staff-id] [--holder-name]` | Grant parking permit |
| `parking-permit-revoke ID --reason [--revoked-on]` | Revoke permit, free the bay |
| `parking-permit-list [--bay-id] [--status] [--as-of]` | Permits with live/expired flags |
| `report-parking [--as-of] [--expiring-within-days]` | Free bays, live and expiring permits |
| `library-item-add --code --title [--kind] [--copies-total] [--loan-days]` | Register library item |
| `library-add-copies ID --copies` | Add copies of an item |
| `library-item-withdraw ID --note` | Withdraw item with no loans out |
| `library-list [--status] [--kind] [--as-of]` | Items with derived availability |
| `library-loan ID --staff-id [--loaned-on]` | Loan a copy to staff |
| `library-return ID [--returned-on] [--condition]` | Return a loan |
| `library-lost ID --note [--lost-on]` | Mark loan lost, shrink copies |
| `library-loan-list [--item-id] [--staff-id] [--status] [--as-of]` | Library loans |
| `report-library [--as-of]` | Availability, outstanding and overdue loans |

See `docs/pat-reminders-parking-library.md`.

| `water-outlet-add --code [--kind] [--premises-id] [--flush-interval-days] [--last-flushed-on]` | Register water outlet |
| `water-check ID --checked-by-staff-id --flushed-minutes --minimum-flush-minutes [--temperature-tenths] [--checked-on] [--action-detail]` | Record flush/temperature check |
| `water-outlet-retire ID --note` | Retire water outlet |
| `water-list [--status] [--kind] [--as-of]` | Outlets with derived flush due dates |
| `water-check-list ID` | Checks for one outlet |
| `report-water [--as-of] [--due-within-days]` | Overdue, out of service, due soon |
| `emergency-light-add --code [--kind] [--premises-id] [--rated-duration-minutes] [--last-tested-on]` | Register emergency light |
| `emergency-light-test ID --tested-by-staff-id [--test-kind] [--duration-minutes] [--tested-on] [--fault-detail] [--remedied]` | Record light test |
| `emergency-light-retire ID --note` | Retire emergency light |
| `emergency-light-list --test-interval-days [--status] [--kind] [--as-of]` | Lights with derived test due dates |
| `emergency-light-test-list ID` | Tests for one light |
| `report-emergency-lighting --test-interval-days [--as-of] [--due-within-days]` | Overdue, out of service, due soon |
| `dse-assessment-add --staff-id --assessed-by-staff-id --review-interval-days [--assessed-on] [--workstation-code] [--outcome]` | Record workstation assessment |
| `dse-action-add ID --title --owner-staff-id --due-on` | Raise DSE action |
| `dse-action-complete ID [--completed-on]` | Complete DSE action |
| `dse-action-cancel ID --note` | Cancel DSE action |
| `dse-assessment-list [--staff-id] [--outcome]` | Workstation assessments |
| `dse-action-list [--assessment-id] [--status] [--as-of]` | DSE actions |
| `report-dse [--as-of] [--due-within-days]` | Never assessed, review overdue, actions |
| `access-equipment-add --code [--kind] [--premises-id] [--inspection-interval-days] [--last-inspected-on]` | Register access equipment |
| `access-inspection ID --inspected-by-staff-id --outcome [--inspected-on] [--defect-detail] [--remedied]` | Record inspection |
| `access-equipment-retire ID --note` | Retire access equipment |
| `access-equipment-list [--status] [--kind] [--as-of]` | Equipment with inspection due dates |
| `access-inspection-list ID` | Inspections for one item |
| `report-access [--as-of] [--due-within-days]` | Overdue, quarantined, due soon |

See `docs/water-lighting-dse-access.md`.

| `asbestos-material-add --code [--kind] [--premises-id] [--condition] [--inspection-interval-days] [--last-inspected-on]` | Register asbestos material |
| `asbestos-inspection ID --inspected-by-staff-id --condition-found [--inspected-on] [--action-required] [--action-detail] [--remedied]` | Record condition inspection |
| `asbestos-encapsulate ID --note` | Encapsulate sound material |
| `asbestos-remove ID --removal-detail [--removed-on]` | Record removal |
| `asbestos-list [--status] [--kind] [--condition] [--as-of]` | Materials with derived inspection due dates |
| `asbestos-inspection-list ID` | Inspections for one material |
| `report-asbestos [--as-of] [--due-within-days]` | Action required, damaged, overdue |
| `chemical-add --code [--product-name] [--hazard-class] [--premises-id] [--containers] [--expires-on] [--assessment-interval-days]` | Register chemical |
| `chemical-assessment ID --assessed-by-staff-id [--controls-in-place] [--assessed-on] [--exposure-route] [--action-detail]` | Record control assessment |
| `chemical-stock-move ID --moved-by-staff-id --delta-containers --reason [--moved-on]` | Record stock movement |
| `chemical-dispose ID --disposal-detail [--disposed-on]` | Record disposal |
| `chemical-list [--status] [--hazard-class] [--as-of]` | Chemicals with expiry and assessment dates |
| `chemical-assessment-list ID` | Assessments for one chemical |
| `chemical-stock-list ID` | Stock moves for one chemical |
| `report-coshh [--as-of] [--due-within-days]` | Quarantined, expired, assessment overdue |
| `lost-property-add --reference --found-by-staff-id [--category] [--found-on] [--premises-id] [--retention-days]` | Register found item |
| `lost-property-return ID --owner-detail --identity-checked [--returned-on]` | Return to checked owner |
| `lost-property-resolve ID --outcome --resolution-detail [--resolved-on]` | Dispose or donate after retention |
| `lost-property-list [--status] [--category] [--as-of]` | Items with derived retention deadlines |
| `report-lost-property [--as-of] [--due-within-days]` | Retention passed, deadline soon |
| `gift-aid-claim-create --reference --period-start --period-end` | Batch unclaimed declared donations |
| `gift-aid-claim-submit ID [--submitted-on]` | Submit draft claim |
| `gift-aid-claim-payment ID --paid-cents [--paid-on]` | Record reclaim payment |
| `gift-aid-claim-return ID --amount-cents [--on]` | Record reclaim on refunded gifts that was given back, or taken off before payment |
| `gift-aid-claim-reject ID --rejection-detail` | Reject claim, release donations |
| `gift-aid-claim-cancel ID --note` | Cancel draft claim, release donations |
| `gift-aid-claim-list [--status]` | Claims |
| `gift-aid-claim-items ID` | Donations in one claim |
| `report-gift-aid [--as-of]` | Unclaimed reclaim, awaiting payment, totals |

See `docs/asbestos-coshh-lost-giftaid.md`.

| `pest-contract-add --code [--pest] [--premises-id] [--visit-interval-days] [--last-visit-on]` | Register pest contract |
| `pest-visit ID --visited-by-staff-id --activity-found [--visited-on] [--treatment-detail]` | Record pest visit |
| `pest-contract-end ID --note` | End pest contract |
| `pest-contract-list [--status] [--pest] [--as-of]` | Contracts with visit due dates |
| `pest-visit-list ID` | Visits for one contract |
| `report-pest [--as-of] [--due-within-days]` | In treatment, visit overdue |
| `salt-store-add --code [--premises-id] [--capacity-kg] [--stock-kg] [--minimum-kg]` | Register salt store |
| `salt-restock ID --kg` | Restock salt store |
| `gritting-run ID --run-by-staff-id --salt-used-kg --gritting-threshold-c-x10 [--forecast-min-c-x10] [--run-on]` | Record gritting run |
| `salt-store-close ID --note` | Close salt store |
| `salt-store-list [--status]` | Salt stores with stock levels |
| `gritting-run-list ID` | Runs for one store |
| `report-gritting [--as-of]` | Below minimum, empty, total stock |
| `air-monitor-add --code [--premises-id] [--calibration-interval-days] [--last-calibrated-on]` | Register CO2 monitor |
| `air-reading ID --recorded-by-staff-id --co2-ppm [--recorded-on] [--occupancy] [--ventilation-action]` | Record CO2 reading |
| `air-monitor-calibrate ID [--calibrated-on]` | Record calibration |
| `air-monitor-retire ID --note` | Retire air monitor |
| `air-monitor-list [--status] [--as-of]` | Monitors with latest band |
| `air-reading-list ID` | Readings for one monitor |
| `report-air [--as-of]` | Poor air, calibration overdue |
| `continuity-exercise --reference --led-by-staff-id [--scenario] [--exercised-on] [--participants]` | Record continuity exercise |
| `continuity-action-add ID --owner-staff-id --action-detail --due-on` | Add follow-up action |
| `continuity-action-complete ID [--completed-on]` | Complete follow-up action |
| `continuity-action-drop ID --note` | Drop follow-up action |
| `continuity-exercise-list [--scenario] [--outcome]` | Continuity exercises |
| `continuity-action-list [--exercise-id] [--status] [--as-of]` | Follow-up actions |
| `report-continuity [--as-of]` | Open and overdue actions |

See `docs/pest-gritting-air-continuity.md`.

| `lift-add --code [--premises-id] [--capacity-persons] [--service-interval-days] [--last-service-on]` | Register lift |
| `lift-service ID --serviced-by-staff-id --outcome [--serviced-on] [--defects-detail]` | Record lift service |
| `lift-decommission ID --note` | Decommission lift |
| `lift-list [--status] [--as-of]` | Lifts with service due dates |
| `lift-service-list ID` | Services for one lift |
| `report-lifts [--as-of] [--due-within-days]` | Isolated, advisory, service overdue |
| `boiler-add --code [--premises-id] [--fuel] [--service-interval-days] [--last-service-on]` | Register boiler |
| `heating-check ID --checked-by-staff-id --flow-temp-c --pressure-bar-x10 [--checked-on]` | Record judged heating check |
| `boiler-service ID [--serviced-on]` | Record boiler service |
| `boiler-decommission ID --note` | Decommission boiler |
| `boiler-list [--status] [--fuel] [--as-of]` | Boilers with latest verdict |
| `heating-check-list ID` | Checks for one boiler |
| `report-heating [--as-of] [--due-within-days]` | Isolated, caution, service overdue |
| `fridge-add --code --target-max-c-x10 [--kind] [--premises-id]` | Register fridge or freezer |
| `fridge-log ID --recorded-by-staff-id --temp-c-x10 [--recorded-on] [--action-detail]` | Record judged temperature log |
| `fridge-retire ID --note` | Retire fridge |
| `fridge-list [--status] [--kind]` | Fridges with latest temperature |
| `fridge-log-list ID` | Temperature logs for one fridge |
| `report-fridges [--as-of]` | Quarantined, warm latest, never logged |
| `defibrillator-add --code --check-interval-days [--premises-id] [--pads-expire-on] [--battery-expire-on]` | Register defibrillator |
| `defibrillator-check ID --checked-by-staff-id --self-test [--checked-on]` | Record readiness check |
| `defibrillator-consumables ID [--pads-expire-on] [--battery-expire-on]` | Replace pads and/or battery |
| `defibrillator-retire ID --note` | Retire defibrillator |
| `defibrillator-list [--status] [--as-of]` | Defibrillators with derived readiness |
| `defibrillator-check-list ID` | Checks for one defibrillator |
| `report-defibrillators [--as-of] [--expiry-within-days]` | Not ready, check overdue, expiring |

See `docs/lifts-heating-fridges-aed.md`.

| `generator-add --code [--premises-id] [--capacity-kva] [--test-interval-days] [--last-test-on]` | Register generator |
| `generator-test ID --tested-by-staff-id --outcome [--tested-on] [--fuel-pct] [--load-pct] [--defects-detail]` | Record load test |
| `generator-decommission ID --note` | Decommission generator |
| `generator-list [--status] [--as-of]` | Generators with derived readiness |
| `generator-test-list ID` | Load tests for one generator |
| `report-generators [--as-of] [--due-within-days]` | Not ready, fuel low, test overdue |
| `ev-charger-add --code [--premises-id] [--connector] [--power-kw-x10] [--inspection-interval-days]` | Register EV charger |
| `ev-charger-inspect ID --inspected-by-staff-id --outcome [--inspected-on] [--defects-detail]` | Record inspection |
| `ev-charger-decommission ID --note` | Decommission EV charger |
| `ev-charger-list [--status] [--connector] [--as-of]` | Chargers with derived availability |
| `ev-charger-inspection-list ID` | Inspections for one charger |
| `report-ev-chargers [--as-of] [--due-within-days]` | Out of service, advisory, overdue |
| `cctv-camera-add --code [--premises-id] [--retention-target-days] [--check-interval-days]` | Register CCTV camera |
| `cctv-check ID --checked-by-staff-id [--checked-on] [--retention-days-observed] [--findings-detail]` | Record judged check |
| `cctv-camera-retire ID --note` | Retire CCTV camera |
| `cctv-camera-list [--status] [--as-of]` | Cameras with latest verdict |
| `cctv-check-list ID` | Checks for one camera |
| `report-cctv [--as-of] [--due-within-days]` | Fault, short retention, check overdue |
| `solar-array-add --code --fault-ratio-pct --underperforming-ratio-pct [--premises-id] [--capacity-kwp-x10] [--panels]` | Register solar array |
| `solar-reading ID --recorded-by-staff-id --generation-kwh-x10 --expected-kwh-x10 [--recorded-on]` | Record judged reading |
| `solar-array-decommission ID --note` | Decommission solar array |
| `solar-array-list [--status] [--as-of]` | Arrays with latest verdict |
| `solar-reading-list ID` | Readings for one array |
| `report-solar [--as-of]` | Fault, underperforming, stale readings |

See `docs/generators-chargers-cctv-solar.md`.

| `ups-add --code --battery-health-floor-pct [--premises-id] [--capacity-va] [--runtime-target-min] [--test-interval-days]` | Register UPS unit |
| `ups-test ID --tested-by-staff-id --outcome [--tested-on] [--battery-health-pct] [--runtime-min] [--defects-detail]` | Record discharge test |
| `ups-decommission ID --note` | Decommission UPS unit |
| `ups-list [--status] [--as-of]` | UPS units with derived readiness |
| `ups-test-list ID` | Discharge tests for one unit |
| `report-ups [--as-of] [--due-within-days]` | Not ready, battery weak, test overdue |
| `intruder-alarm-add --code [--premises-id] [--zones] [--signalling] [--service-interval-days]` | Register alarm panel |
| `intruder-alarm-test ID --tested-by-staff-id --outcome [--tested-on] [--zones-tested] [--zones-failed] [--defects-detail]` | Record panel test |
| `intruder-alarm-decommission ID --note` | Decommission panel |
| `intruder-alarm-list [--status] [--signalling] [--as-of]` | Panels with derived state |
| `intruder-alarm-test-list ID` | Tests for one panel |
| `report-intruder-alarms [--as-of] [--due-within-days]` | Out of service, zones untested, overdue |
| `aircon-add --code --cooling-drop-floor-c-x10 [--premises-id] [--cooling-kw-x10] [--service-interval-days]` | Register aircon unit |
| `aircon-service ID --serviced-by-staff-id --outcome [--serviced-on] [--supply-temp-c-x10] [--return-temp-c-x10] [--defects-detail]` | Record judged service |
| `aircon-decommission ID --note` | Decommission aircon unit |
| `aircon-list [--status] [--as-of]` | Units with latest cooling verdict |
| `aircon-service-list ID` | Services for one unit |
| `report-aircon [--as-of] [--due-within-days]` | Poor cooling, out of service, overdue |
| `auto-door-add --code --closing-force-ceiling-n [--premises-id] [--door-type] [--check-interval-days]` | Register automatic door |
| `auto-door-check ID --checked-by-staff-id --outcome [--checked-on] [--closing-force-n] [--defects-detail]` | Record safety check |
| `auto-door-decommission ID --note` | Decommission door |
| `auto-door-list [--status] [--door-type] [--as-of]` | Doors with derived state |
| `auto-door-check-list ID` | Checks for one door |
| `report-auto-doors [--as-of] [--due-within-days]` | Out of service, force high, overdue |

See `docs/ups-alarms-aircon-doors.md`.

| `lightning-add --code [--premises-id] [--down-conductors] [--earth-ceiling-ohms-x10] [--inspection-interval-days]` | Register lightning system |
| `lightning-inspect ID --inspected-by-staff-id --outcome [--inspected-on] [--conductors-tested] [--conductors-failed] [--earth-resistance-ohms-x10] [--defects-detail]` | Record inspection |
| `lightning-decommission ID --note` | Decommission system |
| `lightning-list [--status] [--as-of]` | Systems with derived state |
| `lightning-inspection-list ID` | Inspections for one system |
| `report-lightning [--as-of] [--due-within-days]` | Out of service, earth high, overdue |
| `compressor-add --code [--premises-id] [--receiver-litres] [--max-pressure-bar-x10] [--examination-interval-days]` | Register air compressor |
| `compressor-examine ID --examined-by-staff-id --outcome [--examined-on] [--working-pressure-bar-x10] [--defects-detail]` | Record examination |
| `compressor-decommission ID --note` | Decommission compressor |
| `compressor-list [--status] [--as-of]` | Compressors with derived state |
| `compressor-examination-list ID` | Examinations for one compressor |
| `report-compressors [--as-of] [--due-within-days]` | Out of service, overpressure, overdue |
| `fuel-tank-add --code [--premises-id] [--fuel-type] [--capacity-litres] [--bund-capacity-litres] [--reserve-pct]` | Register fuel tank |
| `fuel-tank-inspect ID --inspected-by-staff-id --outcome [--inspected-on] [--level-pct] [--defects-detail]` | Record inspection |
| `fuel-tank-decommission ID --note` | Decommission tank |
| `fuel-tank-list [--status] [--fuel-type] [--as-of]` | Tanks with bund and level state |
| `fuel-tank-inspection-list ID` | Inspections for one tank |
| `report-fuel-tanks [--as-of] [--due-within-days]` | Out of service, bund inadequate, low fuel |
| `emergency-shower-add --code [--premises-id] [--shower-flow-floor-x10] [--eyewash-flow-floor-x10] [--check-interval-days]` | Register emergency shower |
| `emergency-shower-check ID --checked-by-staff-id --outcome [--checked-on] [--shower-flow-x10] [--eyewash-flow-x10] [--defects-detail]` | Record activation check |
| `emergency-shower-decommission ID --note` | Decommission shower |
| `emergency-shower-list [--status] [--as-of]` | Showers with derived state |
| `emergency-shower-check-list ID` | Checks for one shower |
| `report-emergency-showers [--as-of] [--due-within-days]` | Out of service, flow low, overdue |

See `docs/lightning-compressors-tanks-showers.md`.

| `gas-detector-add --code [--premises-id] [--gas-type] [--sensor-count] [--alarm-threshold-pct-lel] [--calibration-interval-days]` | Register gas detector |
| `gas-detector-calibrate ID --calibrated-by-staff-id --outcome [--calibrated-on] [--sensors-tested] [--sensors-failed] [--zero-drift-pct] [--span-error-pct] [--defects-detail]` | Record calibration |
| `gas-detector-decommission ID --note` | Decommission detector |
| `gas-detector-list [--status] [--gas-type] [--as-of]` | Detectors with derived state |
| `gas-detector-calibration-list ID` | Calibrations for one detector |
| `report-gas-detectors [--as-of] [--due-within-days]` | Out of service, drift high, overdue |
| `fire-damper-add --code [--premises-id] [--duct-width-mm] [--duct-height-mm] [--fusible-link-c] [--test-interval-days]` | Register fire damper |
| `fire-damper-test ID --tested-by-staff-id --outcome [--tested-on] [--blades-closed-pct] [--defects-detail]` | Record drop test |
| `fire-damper-decommission ID --note` | Decommission damper |
| `fire-damper-list [--status] [--as-of]` | Dampers with derived state |
| `fire-damper-test-list ID` | Tests for one damper |
| `report-fire-dampers [--as-of] [--due-within-days]` | Out of service, obstructed, overdue |
| `smoke-vent-add --code [--premises-id] [--vent-area-m2-x100] [--min-opening-angle-deg] [--test-interval-days]` | Register smoke vent |
| `smoke-vent-test ID --tested-by-staff-id --outcome [--tested-on] [--opening-angle-deg] [--defects-detail]` | Record opening test |
| `smoke-vent-decommission ID --note` | Decommission vent |
| `smoke-vent-list [--status] [--as-of]` | Vents with derived state |
| `smoke-vent-test-list ID` | Tests for one vent |
| `report-smoke-vents [--as-of] [--due-within-days]` | Out of service, angle short, overdue |
| `sewage-pump-add --code [--premises-id] [--pump-count] [--chamber-capacity-litres] [--high-level-pct] [--check-interval-days]` | Register sewage pumping station |
| `sewage-pump-check ID --checked-by-staff-id --outcome [--checked-on] [--pumps-running] [--pumps-failed] [--level-pct] [--defects-detail]` | Record check |
| `sewage-pump-decommission ID --note` | Decommission station |
| `sewage-pump-list [--status] [--as-of]` | Stations with derived state |
| `sewage-pump-check-list ID` | Checks for one station |
| `report-sewage-pumps [--as-of] [--due-within-days]` | Out of service, degraded, high level |

See `docs/gas-dampers-vents-sewage.md`.

| `fume-cupboard-add --code [--premises-id] [--sash-width-mm] [--min-face-velocity-cm-s] [--test-interval-days]` | Register fume cupboard |
| `fume-cupboard-test ID --tested-by-staff-id --outcome [--tested-on] [--face-velocity-cm-s] [--defects-detail]` | Record containment test |
| `fume-cupboard-decommission ID --note` | Decommission cupboard |
| `fume-cupboard-list [--status] [--as-of]` | Cupboards with derived state |
| `fume-cupboard-test-list ID` | Tests for one cupboard |
| `report-fume-cupboards [--as-of] [--due-within-days]` | Out of service, monitor faulty, overdue |
| `autoclave-add --code [--premises-id] [--chamber-litres] [--min-sterilising-temp-c] [--min-hold-minutes] [--test-interval-days]` | Register autoclave |
| `autoclave-test ID --tested-by-staff-id --outcome [--tested-on] [--peak-temp-c] [--hold-minutes] [--defects-detail]` | Record sterilising test |
| `autoclave-decommission ID --note` | Decommission autoclave |
| `autoclave-list [--status] [--as-of]` | Autoclaves with derived state |
| `autoclave-test-list ID` | Tests for one autoclave |
| `report-autoclaves [--as-of] [--due-within-days]` | Out of service, pressure faulty, overdue |
| `hoist-add --code [--premises-id] [--safe-working-load-kg] [--test-interval-days]` | Register hoist |
| `hoist-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-pct-swl] [--defects-detail]` | Record load test |
| `hoist-decommission ID --note` | Decommission hoist |
| `hoist-list [--status] [--as-of]` | Hoists with derived state |
| `hoist-test-list ID` | Tests for one hoist |
| `report-hoists [--as-of] [--due-within-days]` | Out of service, battery faulty, overdue |
| `dock-leveller-add --code [--premises-id] [--capacity-kg] [--platform-width-mm] [--max-drift-mm] [--check-interval-days]` | Register dock leveller |
| `dock-leveller-check ID --checked-by-staff-id --outcome [--checked-on] [--drift-mm] [--defects-detail]` | Record check |
| `dock-leveller-decommission ID --note` | Decommission leveller |
| `dock-leveller-list [--status] [--as-of]` | Levellers with derived state |
| `dock-leveller-check-list ID` | Checks for one leveller |
| `report-dock-levellers [--as-of] [--due-within-days]` | Out of service, safety leg faulty, overdue |

See `docs/cupboards-autoclaves-hoists-levellers.md`.

| `forklift-add --code [--premises-id] [--rated-capacity-kg] [--max-chain-wear-pct] [--test-interval-days]` | Register forklift |
| `forklift-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--chain-wear-pct] [--defects-detail]` | Record thorough examination |
| `forklift-decommission ID --note` | Decommission forklift |
| `forklift-list [--status] [--as-of]` | Forklifts with derived state |
| `forklift-test-list ID` | Tests for one forklift |
| `report-forklifts [--as-of] [--due-within-days]` | Out of service, beacon faulty, overdue |
| `pallet-racking-add --code [--premises-id] [--pallet-positions] [--max-upright-lean-mm] [--check-interval-days]` | Register racking bay |
| `pallet-racking-check ID --checked-by-staff-id --outcome [--checked-on] [--upright-lean-mm] [--defects-detail]` | Record check |
| `pallet-racking-decommission ID --note` | Decommission bay |
| `pallet-racking-list [--status] [--as-of]` | Bays with derived state |
| `pallet-racking-check-list ID` | Checks for one bay |
| `report-pallet-racking [--as-of] [--due-within-days]` | Out of service, notice missing, overdue |
| `access-platform-add --code [--premises-id] [--platform-capacity-kg] [--max-height-cm] [--test-interval-days]` | Register access platform |
| `access-platform-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--defects-detail]` | Record test |
| `access-platform-decommission ID --note` | Decommission platform |
| `access-platform-list [--status] [--as-of]` | Platforms with derived state |
| `access-platform-test-list ID` | Tests for one platform |
| `report-access-platforms [--as-of] [--due-within-days]` | Out of service, battery faulty, overdue |
| `dust-extractor-add --code [--premises-id] [--hood-count] [--min-capture-velocity-cm-s] [--test-interval-days]` | Register dust extractor |
| `dust-extractor-test ID --tested-by-staff-id --outcome [--tested-on] [--capture-velocity-cm-s] [--defects-detail]` | Record test |
| `dust-extractor-decommission ID --note` | Decommission extractor |
| `dust-extractor-list [--status] [--as-of]` | Extractors with derived state |
| `dust-extractor-test-list ID` | Tests for one extractor |
| `report-dust-extractors [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |

See `docs/forklifts-racking-platforms-extractors.md`.

| `overhead-crane-add --code [--premises-id] [--rated-capacity-kg] [--max-rope-wear-pct] [--test-interval-days]` | Register overhead crane |
| `overhead-crane-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--rope-wear-pct] [--defects-detail]` | Record test |
| `overhead-crane-decommission ID --note` | Decommission overhead crane |
| `overhead-crane-list [--status] [--as-of]` | Overhead cranes with derived state |
| `overhead-crane-test-list ID` | Tests for one overhead crane |
| `report-overhead-cranes [--as-of] [--due-within-days]` | Out of service, horn faulty, overdue |
| `conveyor-belt-add --code [--premises-id] [--rated-throughput-kg-h] [--max-belt-wear-pct] [--test-interval-days]` | Register conveyor belt |
| `conveyor-belt-test ID --tested-by-staff-id --outcome [--tested-on] [--throughput-kg-h] [--belt-wear-pct] [--defects-detail]` | Record test |
| `conveyor-belt-decommission ID --note` | Decommission conveyor belt |
| `conveyor-belt-list [--status] [--as-of]` | Conveyor belts with derived state |
| `conveyor-belt-test-list ID` | Tests for one conveyor belt |
| `report-conveyor-belts [--as-of] [--due-within-days]` | Out of service, tracking faulty, overdue |
| `roller-shutter-add --code [--premises-id] [--opening-width-cm] [--opening-height-cm] [--max-closing-force-n] [--max-damaged-slats] [--test-interval-days]` | Register roller shutter |
| `roller-shutter-test ID --tested-by-staff-id --outcome [--tested-on] [--closing-force-n] [--damaged-slats] [--defects-detail]` | Record test |
| `roller-shutter-decommission ID --note` | Decommission roller shutter |
| `roller-shutter-list [--status] [--as-of]` | Roller shutters with derived state |
| `roller-shutter-test-list ID` | Tests for one roller shutter |
| `report-roller-shutters [--as-of] [--due-within-days]` | Out of service, photocell faulty, overdue |
| `waste-compactor-add --code [--premises-id] [--rated-capacity-kg] [--max-hydraulic-pressure-bar] [--test-interval-days]` | Register waste compactor |
| `waste-compactor-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--hydraulic-pressure-bar] [--defects-detail]` | Record test |
| `waste-compactor-decommission ID --note` | Decommission waste compactor |
| `waste-compactor-list [--status] [--as-of]` | Waste compactors with derived state |
| `waste-compactor-test-list ID` | Tests for one waste compactor |
| `report-waste-compactors [--as-of] [--due-within-days]` | Out of service, beacon faulty, overdue |

See `docs/cranes-conveyors-shutters-compactors.md`.

| `escalator-add --code [--premises-id] [--capacity-persons-h] [--max-brake-distance-cm] [--max-missing-comb-teeth] [--test-interval-days]` | Register escalator |
| `escalator-test ID --tested-by-staff-id --outcome [--tested-on] [--brake-distance-cm] [--missing-comb-teeth] [--defects-detail]` | Record test |
| `escalator-decommission ID --note` | Decommission escalator |
| `escalator-list [--status] [--as-of]` | Escalators with derived state |
| `escalator-test-list ID` | Tests for one escalator |
| `report-escalators [--as-of] [--due-within-days]` | Out of service, handrail faulty, overdue |
| `pressure-vessel-add --code [--premises-id] [--volume-litres] [--design-pressure-bar] [--max-wall-loss-pct] [--test-interval-days]` | Register pressure vessel |
| `pressure-vessel-test ID --tested-by-staff-id --outcome [--tested-on] [--test-pressure-bar] [--wall-loss-pct] [--defects-detail]` | Record test |
| `pressure-vessel-decommission ID --note` | Decommission pressure vessel |
| `pressure-vessel-list [--status] [--as-of]` | Pressure vessels with derived state |
| `pressure-vessel-test-list ID` | Tests for one pressure vessel |
| `report-pressure-vessels [--as-of] [--due-within-days]` | Out of service, nameplate faulty, overdue |
| `cold-room-add --code [--premises-id] [--storage-volume-m3] [--max-pull-down-minutes] [--max-door-seal-gap-mm] [--test-interval-days]` | Register cold room |
| `cold-room-test ID --tested-by-staff-id --outcome [--tested-on] [--pull-down-minutes] [--door-seal-gap-mm] [--defects-detail]` | Record test |
| `cold-room-decommission ID --note` | Decommission cold room |
| `cold-room-list [--status] [--as-of]` | Cold rooms with derived state |
| `cold-room-test-list ID` | Tests for one cold room |
| `report-cold-rooms [--as-of] [--due-within-days]` | Out of service, light faulty, overdue |
| `vehicle-lift-add --code [--premises-id] [--rated-capacity-kg] [--max-arm-wear-pct] [--test-interval-days]` | Register vehicle lift |
| `vehicle-lift-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--arm-wear-pct] [--defects-detail]` | Record test |
| `vehicle-lift-decommission ID --note` | Decommission vehicle lift |
| `vehicle-lift-list [--status] [--as-of]` | Vehicle lifts with derived state |
| `vehicle-lift-test-list ID` | Tests for one vehicle lift |
| `report-vehicle-lifts [--as-of] [--due-within-days]` | Out of service, pad faulty, overdue |

See `docs/escalators-vessels-coldrooms-vehiclelifts.md`.

| `fire-sprinkler-add --code [--premises-id] [--protected-area-m2] [--min-pressure-bar] [--max-obstructed-heads] [--test-interval-days]` | Register fire sprinkler |
| `fire-sprinkler-test ID --tested-by-staff-id --outcome [--tested-on] [--pressure-bar] [--obstructed-heads] [--defects-detail]` | Record test |
| `fire-sprinkler-decommission ID --note` | Decommission fire sprinkler |
| `fire-sprinkler-list [--status] [--as-of]` | Fire sprinklers with derived state |
| `fire-sprinkler-test-list ID` | Tests for one fire sprinkler |
| `report-fire-sprinklers [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `pool-plant-add --code [--premises-id] [--pool-volume-m3] [--min-free-chlorine-tenths] [--max-combined-chlorine-tenths] [--test-interval-days]` | Register pool plant |
| `pool-plant-test ID --tested-by-staff-id --outcome [--tested-on] [--free-chlorine-tenths] [--combined-chlorine-tenths] [--defects-detail]` | Record test |
| `pool-plant-decommission ID --note` | Decommission pool plant |
| `pool-plant-list [--status] [--as-of]` | Pool plants with derived state |
| `pool-plant-test-list ID` | Tests for one pool plant |
| `report-pool-plants [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `scaffold-tower-add --code [--premises-id] [--rated-capacity-kg] [--max-damaged-boards] [--test-interval-days]` | Register scaffold tower |
| `scaffold-tower-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--damaged-boards] [--defects-detail]` | Record test |
| `scaffold-tower-decommission ID --note` | Decommission scaffold tower |
| `scaffold-tower-list [--status] [--as-of]` | Scaffold towers with derived state |
| `scaffold-tower-test-list ID` | Tests for one scaffold tower |
| `report-scaffold-towers [--as-of] [--due-within-days]` | Out of service, tag faulty, overdue |
| `welding-set-add --code [--premises-id] [--rated-current-a] [--min-insulation-mohm] [--max-damaged-cables] [--test-interval-days]` | Register welding set |
| `welding-set-test ID --tested-by-staff-id --outcome [--tested-on] [--insulation-mohm] [--damaged-cables] [--defects-detail]` | Record test |
| `welding-set-decommission ID --note` | Decommission welding set |
| `welding-set-list [--status] [--as-of]` | Welding sets with derived state |
| `welding-set-test-list ID` | Tests for one welding set |
| `report-welding-sets [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |

See `docs/sprinklers-poolplants-scaffolds-welding.md`.

| `fire-extinguisher-add --code [--premises-id] [--capacity-kg] [--min-pressure-tenths-bar] [--max-damaged-parts] [--test-interval-days]` | Register fire extinguisher |
| `fire-extinguisher-test ID --tested-by-staff-id --outcome [--tested-on] [--pressure-tenths-bar] [--damaged-parts] [--defects-detail]` | Record test |
| `fire-extinguisher-decommission ID --note` | Decommission fire extinguisher |
| `fire-extinguisher-list [--status] [--as-of]` | Fire extinguishers with derived state |
| `fire-extinguisher-test-list ID` | Tests for one fire extinguisher |
| `report-fire-extinguishers [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `water-heater-add --code [--premises-id] [--capacity-litres] [--min-stored-temp-c] [--max-outlet-temp-c] [--test-interval-days]` | Register water heater |
| `water-heater-test ID --tested-by-staff-id --outcome [--tested-on] [--stored-temp-c] [--outlet-temp-c] [--defects-detail]` | Record test |
| `water-heater-decommission ID --note` | Decommission water heater |
| `water-heater-list [--status] [--as-of]` | Water heaters with derived state |
| `water-heater-test-list ID` | Tests for one water heater |
| `report-water-heaters [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `tail-lift-add --code [--premises-id] [--rated-capacity-kg] [--max-damaged-parts] [--test-interval-days]` | Register tail lift |
| `tail-lift-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--damaged-parts] [--defects-detail]` | Record test |
| `tail-lift-decommission ID --note` | Decommission tail lift |
| `tail-lift-list [--status] [--as-of]` | Tail lifts with derived state |
| `tail-lift-test-list ID` | Tests for one tail lift |
| `report-tail-lifts [--as-of] [--due-within-days]` | Out of service, beacon faulty, overdue |
| `extraction-hood-add --code [--premises-id] [--hood-width-mm] [--min-face-velocity-tenths] [--max-blocked-filter-pct] [--test-interval-days]` | Register extraction hood |
| `extraction-hood-test ID --tested-by-staff-id --outcome [--tested-on] [--face-velocity-tenths] [--blocked-filter-pct] [--defects-detail]` | Record test |
| `extraction-hood-decommission ID --note` | Decommission extraction hood |
| `extraction-hood-list [--status] [--as-of]` | Extraction hoods with derived state |
| `extraction-hood-test-list ID` | Tests for one extraction hood |
| `report-extraction-hoods [--as-of] [--due-within-days]` | Out of service, light faulty, overdue |

See `docs/extinguishers-waterheaters-taillifts-hoods.md`.

| `fire-door-add --code [--premises-id] [--door-width-mm] [--max-gap-mm] [--max-damaged-seals] [--test-interval-days]` | Register fire door |
| `fire-door-test ID --tested-by-staff-id --outcome [--tested-on] [--gap-mm] [--damaged-seals] [--defects-detail]` | Record test |
| `fire-door-decommission ID --note` | Decommission fire door |
| `fire-door-list [--status] [--as-of]` | Fire doors with derived state |
| `fire-door-test-list ID` | Tests for one fire door |
| `report-fire-doors [--as-of] [--due-within-days]` | Out of service, signage faulty, overdue |
| `car-park-barrier-add --code [--premises-id] [--boom-length-mm] [--max-closing-force-n] [--max-damaged-parts] [--test-interval-days]` | Register car park barrier |
| `car-park-barrier-test ID --tested-by-staff-id --outcome [--tested-on] [--closing-force-n] [--damaged-parts] [--defects-detail]` | Record test |
| `car-park-barrier-decommission ID --note` | Decommission car park barrier |
| `car-park-barrier-list [--status] [--as-of]` | Car park barriers with derived state |
| `car-park-barrier-test-list ID` | Tests for one car park barrier |
| `report-car-park-barriers [--as-of] [--due-within-days]` | Out of service, beacon faulty, overdue |
| `commercial-dishwasher-add --code [--premises-id] [--racks-per-hour] [--min-wash-temp-c] [--max-cycle-minutes] [--test-interval-days]` | Register commercial dishwasher |
| `commercial-dishwasher-test ID --tested-by-staff-id --outcome [--tested-on] [--wash-temp-c] [--cycle-minutes] [--defects-detail]` | Record test |
| `commercial-dishwasher-decommission ID --note` | Decommission commercial dishwasher |
| `commercial-dishwasher-list [--status] [--as-of]` | Commercial dishwashers with derived state |
| `commercial-dishwasher-test-list ID` | Tests for one commercial dishwasher |
| `report-commercial-dishwashers [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |
| `laundry-dryer-add --code [--premises-id] [--capacity-kg] [--max-exhaust-temp-c] [--max-lint-blockage-pct] [--test-interval-days]` | Register laundry dryer |
| `laundry-dryer-test ID --tested-by-staff-id --outcome [--tested-on] [--exhaust-temp-c] [--lint-blockage-pct] [--defects-detail]` | Record test |
| `laundry-dryer-decommission ID --note` | Decommission laundry dryer |
| `laundry-dryer-list [--status] [--as-of]` | Laundry dryers with derived state |
| `laundry-dryer-test-list ID` | Tests for one laundry dryer |
| `report-laundry-dryers [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |

See `docs/firedoors-barriers-dishwashers-dryers.md`.

| `commercial-oven-add --code [--premises-id] [--trays] [--min-oven-temp-c] [--max-temp-deviation-c] [--test-interval-days]` | Register commercial oven |
| `commercial-oven-test ID --tested-by-staff-id --outcome [--tested-on] [--oven-temp-c] [--temp-deviation-c] [--defects-detail]` | Record test |
| `commercial-oven-decommission ID --note` | Decommission commercial oven |
| `commercial-oven-list [--status] [--as-of]` | Commercial ovens with derived state |
| `commercial-oven-test-list ID` | Tests for one commercial oven |
| `report-commercial-ovens [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |
| `ice-machine-add --code [--premises-id] [--output-kg-per-day] [--min-output-kg] [--max-scale-buildup-pct] [--test-interval-days]` | Register ice machine |
| `ice-machine-test ID --tested-by-staff-id --outcome [--tested-on] [--output-kg] [--scale-buildup-pct] [--defects-detail]` | Record test |
| `ice-machine-decommission ID --note` | Decommission ice machine |
| `ice-machine-list [--status] [--as-of]` | Ice machines with derived state |
| `ice-machine-test-list ID` | Tests for one ice machine |
| `report-ice-machines [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |
| `stairlift-add --code [--premises-id] [--capacity-kg] [--max-travel-time-seconds] [--max-damaged-parts] [--test-interval-days]` | Register stairlift |
| `stairlift-test ID --tested-by-staff-id --outcome [--tested-on] [--travel-time-seconds] [--damaged-parts] [--defects-detail]` | Record test |
| `stairlift-decommission ID --note` | Decommission stairlift |
| `stairlift-list [--status] [--as-of]` | Stairlifts with derived state |
| `stairlift-test-list ID` | Tests for one stairlift |
| `report-stairlifts [--as-of] [--due-within-days]` | Out of service, call button faulty, overdue |
| `window-cradle-add --code [--premises-id] [--platform-length-mm] [--min-load-test-kg] [--max-damaged-strands] [--test-interval-days]` | Register window cradle |
| `window-cradle-test ID --tested-by-staff-id --outcome [--tested-on] [--load-test-kg] [--damaged-strands] [--defects-detail]` | Record test |
| `window-cradle-decommission ID --note` | Decommission window cradle |
| `window-cradle-list [--status] [--as-of]` | Window cradles with derived state |
| `window-cradle-test-list ID` | Tests for one window cradle |
| `report-window-cradles [--as-of] [--due-within-days]` | Out of service, beacon faulty, overdue |

See `docs/ovens-icemachines-stairlifts-cradles.md`.

| `mobility-scooter-add --code [--premises-id] [--range-km] [--min-battery-range-km] [--max-tyre-wear-pct] [--test-interval-days]` | Register mobility scooter |
| `mobility-scooter-test ID --tested-by-staff-id --outcome [--tested-on] [--battery-range-km] [--tyre-wear-pct] [--defects-detail]` | Record test |
| `mobility-scooter-decommission ID --note` | Decommission mobility scooter |
| `mobility-scooter-list [--status] [--as-of]` | Mobility scooters with derived state |
| `mobility-scooter-test-list ID` | Tests for one mobility scooter |
| `report-mobility-scooters [--as-of] [--due-within-days]` | Out of service, light faulty, overdue |
| `hearing-loop-add --code [--premises-id] [--seats-covered] [--min-field-strength-ma-per-m] [--max-background-noise-db] [--test-interval-days]` | Register hearing loop |
| `hearing-loop-test ID --tested-by-staff-id --outcome [--tested-on] [--field-strength-ma-per-m] [--background-noise-db] [--defects-detail]` | Record test |
| `hearing-loop-decommission ID --note` | Decommission hearing loop |
| `hearing-loop-list [--status] [--as-of]` | Hearing loops with derived state |
| `hearing-loop-test-list ID` | Tests for one hearing loop |
| `report-hearing-loops [--as-of] [--due-within-days]` | Out of service, sign faulty, overdue |
| `water-softener-add --code [--premises-id] [--flow-litres-per-minute] [--min-salt-level-pct] [--max-output-hardness-mg-l] [--test-interval-days]` | Register water softener |
| `water-softener-test ID --tested-by-staff-id --outcome [--tested-on] [--salt-level-pct] [--output-hardness-mg-l] [--defects-detail]` | Record test |
| `water-softener-decommission ID --note` | Decommission water softener |
| `water-softener-list [--status] [--as-of]` | Water softeners with derived state |
| `water-softener-test-list ID` | Tests for one water softener |
| `report-water-softeners [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |
| `heat-pump-add --code [--premises-id] [--heating-kw] [--min-cop-tenths] [--max-refrigerant-leak-grams] [--test-interval-days]` | Register heat pump |
| `heat-pump-test ID --tested-by-staff-id --outcome [--tested-on] [--cop-tenths] [--refrigerant-leak-grams] [--defects-detail]` | Record test |
| `heat-pump-decommission ID --note` | Decommission heat pump |
| `heat-pump-list [--status] [--as-of]` | Heat pumps with derived state |
| `heat-pump-test-list ID` | Tests for one heat pump |
| `report-heat-pumps [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |

See `docs/scooters-loops-softeners-heatpumps.md`.

| `rainwater-tank-add --code [--premises-id] [--capacity-litres] [--min-stored-level-litres] [--max-filter-blockage-pct] [--test-interval-days]` | Register rainwater tank |
| `rainwater-tank-test ID --tested-by-staff-id --outcome [--tested-on] [--stored-level-litres] [--filter-blockage-pct] [--defects-detail]` | Record test |
| `rainwater-tank-decommission ID --note` | Decommission rainwater tank |
| `rainwater-tank-list [--status] [--as-of]` | Rainwater tanks with derived state |
| `rainwater-tank-test-list ID` | Tests for one rainwater tank |
| `report-rainwater-tanks [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `pressure-washer-add --code [--premises-id] [--flow-litres-per-minute] [--min-outlet-pressure-bar-tenths] [--max-hose-damage-count] [--test-interval-days]` | Register pressure washer |
| `pressure-washer-test ID --tested-by-staff-id --outcome [--tested-on] [--outlet-pressure-bar-tenths] [--hose-damage-count] [--defects-detail]` | Record test |
| `pressure-washer-decommission ID --note` | Decommission pressure washer |
| `pressure-washer-list [--status] [--as-of]` | Pressure washers with derived state |
| `pressure-washer-test-list ID` | Tests for one pressure washer |
| `report-pressure-washers [--as-of] [--due-within-days]` | Out of service, gauge faulty, overdue |
| `dehumidifier-add --code [--premises-id] [--extraction-litres-per-day] [--min-extraction-rate-litres-per-day] [--max-tank-level-pct] [--test-interval-days]` | Register dehumidifier |
| `dehumidifier-test ID --tested-by-staff-id --outcome [--tested-on] [--extraction-rate-litres-per-day] [--tank-level-pct] [--defects-detail]` | Record test |
| `dehumidifier-decommission ID --note` | Decommission dehumidifier |
| `dehumidifier-list [--status] [--as-of]` | Dehumidifiers with derived state |
| `dehumidifier-test-list ID` | Tests for one dehumidifier |
| `report-dehumidifiers [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |
| `water-cooler-add --code [--premises-id] [--flow-litres-per-hour] [--min-flow-rate-litres-per-hour] [--max-outlet-temp-c] [--test-interval-days]` | Register water cooler |
| `water-cooler-test ID --tested-by-staff-id --outcome [--tested-on] [--flow-rate-litres-per-hour] [--outlet-temp-c] [--defects-detail]` | Record test |
| `water-cooler-decommission ID --note` | Decommission water cooler |
| `water-cooler-list [--status] [--as-of]` | Water coolers with derived state |
| `water-cooler-test-list ID` | Tests for one water cooler |
| `report-water-coolers [--as-of] [--due-within-days]` | Out of service, display faulty, overdue |

See `docs/tanks-washers-dehumidifiers-coolers.md`.
