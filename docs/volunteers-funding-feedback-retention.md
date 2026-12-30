# Volunteers, funding, feedback and retention

Four administrative subsystems added in 0.4.0. All are operations
only: they coordinate people, money, satisfaction measurement and
file lifecycle. None of them gives legal advice or decides what a
clinic's professional obligations require.

## Volunteers

Pipeline: `applicant -> screening -> training -> active`, with
`paused`, `exited` and `rejected` off-ramps (exits and rejections
need a recorded reason; a former volunteer may reapply).

```bash
casebridge --actor "Ana Ruiz" volunteer-add --name "Vera Vol" \
  --applied-on 2026-01-02 --languages en,es --skills housing,benefits
casebridge --actor "Ana Ruiz" volunteer-training-record 1 --kind induction \
  --course "Welcome" --completed-on 2026-01-10 --valid-months 24
# safeguarding and confidentiality likewise, then:
casebridge --actor "Ana Ruiz" volunteer-transition 1 --to screening --on 2026-01-11
casebridge --actor "Ana Ruiz" volunteer-transition 1 --to training --on 2026-01-11
casebridge --actor "Ana Ruiz" volunteer-transition 1 --to active \
  --on 2026-01-12 --supervisor-id 2
casebridge --actor "Ana Ruiz" volunteer-supervision-add 1 --supervisor-id 2 \
  --held-on 2026-02-01 --interval-days 90
casebridge --actor "Ana Ruiz" volunteer-hours-log 1 --worked-on 2026-02-03 \
  --minutes 180 --activity "intake desk" --programme-id 1
casebridge report-volunteers --as-of 2026-02-15
```

Activation is refused until induction, safeguarding and
confidentiality training are current (not expired) and a supervisor
is named. `report-volunteers` lists active volunteers whose
training has since lapsed, overdue or missing supervision, training
expiring within 60 days, pipeline waiting time, and hours in the
period overall and per programme. Logged minutes for one day cannot
exceed 24 hours.

## Programmes and funding grants

Money is integer cents everywhere; floats never touch the ledger.

```bash
casebridge --actor "Ana Ruiz" programme-add --name "Housing Clinic" --issue housing
casebridge --actor "Ana Ruiz" grant-add --programme-id 1 \
  --funder "City Foundation" --reference CF-2026-1 \
  --amount-cents 1000000 --starts-on 2026-01-01 --ends-on 2026-12-31 \
  --reporting-due-on 2026-07-15
casebridge --actor "Ana Ruiz" grant-transition 1 --to awarded
casebridge --actor "Ana Ruiz" grant-transition 1 --to active
casebridge --actor "Ana Ruiz" grant-budget 1 --category staffing --allocated-cents 600000
casebridge --actor "Ana Ruiz" grant-expense 1 --category staffing \
  --amount-cents 50000 --spent-on 2026-03-01 \
  --description "March payroll" --approved-by 2
casebridge report-funding --as-of 2026-04-01 \
  --overspend-margin-percent 10 --ending-within-days 60  # your clinic's thresholds
```

Budget lines may not over-allocate the grant, and a line cannot be
cut below what its category already spent. Expenses need an awarded
or active grant, must fall inside the grant period, and cannot
exceed their category line (when one exists) or the grant total.
Voiding an expense keeps the row for audit and frees the budget.
`grant-show` and `report-funding` report spent/remaining, burn rate
per day, projected exhaustion, period elapsed vs spent percent,
reporting deadlines, and attention flags (reporting overdue,
spending ahead of period by more than your clinic's margin, ending
within your clinic's chosen window). Both thresholds are required
arguments; the program invents neither.

## Anonymised client feedback

Responses have no person, intake or matter reference — there is no
column to join back to a client. An optional invitation token is
stored only as a SHA-256 hash, so one paper form cannot be counted
twice and the token itself never lands in the database.

```bash
casebridge --actor "Ana Ruiz" survey-create --title "Spring satisfaction" \
  --programme-id 1 --opens-on 2026-03-01 --closes-on 2026-03-31 \
  --response-target 50
casebridge --actor "Ana Ruiz" survey-transition 1 --to open --on 2026-03-01
casebridge --actor "Ana Ruiz" feedback-add 1 --submitted-on 2026-03-05 \
  --overall 5 --access 4 --communication 5 --respect 5 \
  --recommend yes --channel paper --language es --token FORM-001
casebridge report-feedback 1
casebridge feedback-comments 1   # staff review only
```

Ratings are 1–5; only `overall` is required. The aggregate report
shows averages, the overall distribution, recommend percentage and
progress against the response target, with breakdowns by issue
area, language and channel. Any breakdown cell with fewer than the
small-cell threshold (default 5) of responses is suppressed.
Free-text comments are counted in the report but never quoted;
`feedback-comments` is the staff-only review path, so treat its
output as potentially identifying and handle it accordingly.

## Retention schedule and legal holds

Policies are the clinic's own choices. `retention-policy-seed`
creates example periods (closed matters 84 months, declined
intakes 24, verified documents 84, finished referrals 36) purely
as a starting point — review them against your obligations before
relying on them.

```bash
casebridge --actor "Ana Ruiz" retention-policy-seed
casebridge --actor "Ana Ruiz" retention-generate
casebridge report-retention --as-of 2026-03-15 --within-days 90
casebridge --actor "Ana Ruiz" retention-hold 3 --reason "funder audit" \
  --placed-by 2 --placed-on 2026-03-16
casebridge --actor "Ana Ruiz" retention-release 3 --reason "audit complete" \
  --released-on 2026-05-01
casebridge --actor "Ana Ruiz" retention-archive 3 --archived-on 2026-05-02
casebridge --actor "Ana Ruiz" retention-destroy 3 --destroyed-on 2033-02-01 \
  --method "cross-cut shredding" --approved-by 2
```

Generation is idempotent and covers closed matters, declined
intakes, settled documents and completed/declined referrals.
`--recalculate` re-derives retain-until dates for still-retained,
unheld items after a policy change. A legal-hold flag blocks both
archiving and destruction, and held items never appear on the due
list. Destruction is refused before the retain-until date and
always needs a named staff approver and a recorded method; it
records the event and deletes nothing, so the audit trail survives.
`retention-extend` records a review outcome that keeps a file
longer, with a reason.
