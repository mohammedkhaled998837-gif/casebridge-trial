# Clinic sessions, checklist templates, partners and funder reporting

Round 3 additions. All of this is operations coordination; none of
it assesses a case or gives legal advice.

## Clinic sessions

A session is a scheduled clinic block with a seat capacity, an
optional issue area, assigned staff (lead/support) and interpreters
booked per language:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" session-create \
  --title "Housing clinic" --starts-at 2026-02-02T09:00:00+00:00 \
  --ends-at 2026-02-02T12:00:00+00:00 --capacity 12 --max-session-hours 8 \
  --issue housing \
  --lead-staff-id 1 --staff-id 2
casebridge --db clinic.db --actor "Ana Ruiz" session-book 1 \
  --person-id 7 --booked-on 2026-01-20 --matter-id 3
casebridge --db clinic.db --json session-show 1
```

Rules:

- The longest session is the clinic's own `--max-session-hours`,
  stated on every `session-create`; the program invents no maximum.
- Staff and interpreters are overlap-checked against appointments
  and other sessions; booked clients likewise.
- Bookings fill seats in order; overflow waitlists with a position.
  Cancelling a booked seat promotes the waitlist head automatically.
- A booking whose language no assigned staff member or interpreter
  covers is flagged `interpreter_needed`, and `session-show` lists
  `languages_needed` so coverage can be booked before the day:
  `session-assign-interpreter ID --interpreter-id N --language pt`
  (coverage, mode and overlap checked).
- `session-complete` refuses while booked seats have no attendance
  outcome (`session-booking-resolve ... --outcome attended|no_show|cancelled`);
  waitlisted bookings are cancelled on completion.
- `session-cancel --reason ...` cancels open bookings with the reason
  recorded on each.

## Document checklist templates

Define a checklist once per matter type and apply it:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" checklist-template-add \
  --name "Housing standard" --issue housing \
  --item "Tenancy deposit records" --optional-item "Photos of condition"
casebridge --db clinic.db --actor "Ana Ruiz" checklist-apply 1 --matter-id 3
casebridge --db clinic.db --json checklist-progress 3
```

Applying adds only missing documents (existing names are skipped and
reported), refuses issue-area mismatches and closed matters, and
records which template item each document came from. Removing a
template item never deletes documents already on matters.
Deactivated templates cannot be applied.

## Partners and referral follow-ups

```bash
casebridge --db clinic.db --actor "Ana Ruiz" partner-add \
  --organisation "Housing Alliance" --issues housing,benefits \
  --response-target-days 7
casebridge --db clinic.db --actor "Ana Ruiz" referral-add \
  --partner-id 1 --reason "Specialist help" --sent-on 2026-01-10 --matter-id 3
casebridge --db clinic.db --actor "Ana Ruiz" referral-followup-add 1 --due-on 2026-01-17
casebridge --db clinic.db --actor "Ana Ruiz" referral-followup-complete 1 \
  --completed-on 2026-01-16 --outcome "Confirmed receipt" --next-due-on 2026-01-23
casebridge --db clinic.db --json report-partners --today 2026-01-20
```

Partner-linked referrals check issue coverage; the organisation name
comes from the partner record. Follow-ups chain with `--next-due-on`
while the referral is open. `report-partners` shows open referrals,
oldest age, how many are beyond the partner's response target, and
overdue follow-ups. A partner with open referrals cannot be
deactivated.

## Outcomes and funder reporting

Matter closure can record an administrative outcome code
(`advice_only`, `negotiated_settlement`, `formal_decision`,
`withdrawn`, `referred_out`, `client_uncontactable`, `other`), or it
can be recorded/corrected later with `matter-outcome`. Codes
describe how work ended operationally, not the merits of a case.

```bash
casebridge --db clinic.db --json report-funder \
  --since 2026-01-01 --until 2026-03-31 --small-cell-threshold 5
```

The funder report is anonymised aggregates only: no names, record
ids or free text. Cells smaller than the threshold are suppressed
(`{"count": null, "suppressed": true}`) so small groups cannot be
identified by elimination; totals and the median days to close are
exact. Period filters use each record's own date.
