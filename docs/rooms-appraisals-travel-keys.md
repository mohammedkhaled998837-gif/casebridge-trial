# Rooms, appraisals, travel claims, site keys

Operations only. These four registers coordinate the clinic's
physical and staff logistics. None of them assesses a client's case,
scores a staff member, or calculates pay.

## Rooms and bookings

A room belongs to a premises record and carries its capacity and
access features: `step_free`, `hearing_loop`, and `confidential`
(suitable for client meetings that must not be overheard).

```bash
casebridge --db clinic.db --actor "Ana Ruiz" room-add \
  --premises-id 1 --code R1 --name "Interview 1" --capacity 3 \
  --step-free --confidential
casebridge --db clinic.db --actor "Ana Ruiz" room-book \
  --room-id 1 --title "Client meeting" \
  --starts-at 2027-01-10T10:00:00+00:00 --ends-at 2027-01-10T11:00:00+00:00 \
  --booked-by-staff-id 1 --attendees 2 \
  --min-booking-minutes 15 --max-booking-minutes 720
casebridge --db clinic.db --json room-available \
  --starts-at 2027-01-10T10:00:00+00:00 --ends-at 2027-01-10T11:00:00+00:00 \
  --attendees 2 --confidential \
  --min-booking-minutes 15 --max-booking-minutes 720
```

Rules:

- A room code is unique per premises; closing a room is refused
  while future bookings remain.
- Booking duration limits are the clinic's own choice, stated on
  every booking, series and availability search as
  `--min-booking-minutes` / `--max-booking-minutes` (the 15/720 in
  the examples above are that clinic's numbers, not defaults);
  bookings must fit the room's
  capacity, and are refused when they overlap a live booking in the
  same room. Adjacent bookings (one ends as the next starts) are
  fine. Cancelling frees the slot.
- `room-book-series` books a repeating series atomically: every
  occurrence is clash-checked first, so a series is booked whole or
  not at all.
- `room-available` returns the smallest sufficient room first, so
  large rooms stay free for groups, and filters on access features.
- `report-rooms` shows utilisation minutes, no-show rates, idle
  rooms, and — as a confidentiality guard — upcoming client meetings
  booked into rooms not marked confidential. The attention report
  raises those at high severity.
- Booking titles can name clients. They never export as a CSV
  register and never enter audit details.

## Staff appraisals

An appraisal cycle covers a period with a due date. Each staff
member has at most one appraisal per cycle, reviewed by a
supervisor or coordinator who is never the staff member themselves.

```bash
casebridge --db clinic.db --actor "Ana Ruiz" appraisal-cycle-add \
  --code FY26 --title "FY26 appraisals" \
  --period-start 2025-04-01 --period-end 2026-03-31 --due-on 2026-04-30
casebridge --db clinic.db --actor "Ana Ruiz" appraisal-cycle-transition 1 --status open
casebridge --db clinic.db --actor "Ana Ruiz" appraisal-schedule \
  --cycle-id 1 --staff-id 1 --reviewer-staff-id 2
casebridge --db clinic.db --actor "Ana Ruiz" appraisal-objective-add \
  --appraisal-id 1 --title "Clear housing backlog" --weight-pct 60
```

Flow: `scheduled` → `self_review` (staff submission recorded) →
`held` (reviewer records a rating from `exceeds` / `meets` /
`developing` / `below` and an optional summary) → `completed`,
which requires every objective to have a recorded outcome
(`achieved`, `partially_achieved`, `not_achieved`, `carried_over`).
Objective weights are capped at 100% per appraisal.

`appraisal-carry-over` copies `carried_over` objectives into the
same staff member's appraisal in a later cycle, skipping duplicates
and anything that would break the weight cap.

Closing a cycle with unfinished appraisals requires a recorded
closure note. `report-appraisals` shows completion rates, overdue
cycles, staff without an appraisal in an open cycle, and aggregate
rating/objective counts. Ratings and summaries are personnel
records: they never export as a CSV register and never enter audit
details. Casebridge records the reviewer's judgement; it never
scores or ranks anyone itself.

## Staff travel and mileage claims

The mileage rate is the exception to the money input convention.
`--rate-cents-per-km 45` takes an integer count of minor units. With
two decimal places the example below pays 40 × 0.45 + 6.00 = 24.00.
The clinic supplies its own rate. `matter-costs` lists these claims
under `travel_claims` and adds paid journeys to `total_paid_cents`.

One claim is one journey: purpose, destination, mode, distance and
the clinic's configured per-kilometre rate, plus other costs
(fares, parking). The total — distance × rate + other costs — is
snapshot at claim time, so a later rate change never rewrites
history.

```bash
casebridge --db clinic.db --actor "Ana Ruiz" travel-claim-add \
  --reference TRV-1 --staff-id 1 --purpose "Court duty cover" \
  --travelled-on 2026-12-01 --distance-km 40 --rate-cents-per-km 45 \
  --other-costs-cents 6
casebridge --db clinic.db --actor "Ana Ruiz" travel-claim-submit 1 --on 2026-12-02
casebridge --db clinic.db --actor "Ana Ruiz" travel-claim-decide 1 \
  --decision approved --approver-staff-id 2 --on 2026-12-05
casebridge --db clinic.db --actor "Ana Ruiz" travel-claim-pay 1 --on 2026-12-20
```

Rules:

- Distance modes (`car`, `motorcycle`, `bicycle`) must record a
  distance and the rate applied; every claim must total more than
  zero; journeys cannot be in the future.
- A likely duplicate (same staff, date, purpose and total as a live
  claim) is refused so the same journey is not paid twice.
- Approval is segregated: a supervisor or coordinator who is not
  the claimant. Rejection requires a note. Payment is recorded
  separately from approval.
- `report-travel --decision-target-days N --payment-target-days N`
  ages submitted and approved-but-unpaid claims against the clinic's
  own targets, both required; the program invents neither. The
  attention report judges travel aging by the clinic's attention
  window instead.
  `travel-summary` totals approved/paid claims by month, staff
  member and mode; `travel-stale-drafts` finds drafts never
  submitted.
- Purpose and destination can identify clients; they never export
  as a CSV register and never enter audit details. This is not
  payroll and calculates no pay or tax.

## Site keys

Physical keys, fobs and cards are tracked by a label the clinic
chooses ("front door", "records cabinet") and their issue history:
who holds the key, since when, and when it is due back.

```bash
casebridge --db clinic.db --actor "Ana Ruiz" key-add \
  --code K1 --label "Front door" --premises-id 1
casebridge --db clinic.db --actor "Ana Ruiz" key-issue \
  --key-id 1 --staff-id 1 --issued-on 2026-12-01 --due-back-on 2026-12-08
casebridge --db clinic.db --actor "Ana Ruiz" key-audit --codes K2,F1
casebridge --db clinic.db --actor "Ana Ruiz" key-return \
  --key-id 1 --returned-on 2026-12-05
```

Rules:

- Only an `available` key can be issued, and only to active staff.
  A damaged return requires a note.
- A lost key stays on the register as `lost` (with its last issue
  closed as lost) until `key-found` or retirement, so the gap stays
  visible. An issued key cannot be retired.
- `report-keys` shows holders, overdue returns, lost keys, and —
  as a leaver-process guard — inactive staff still holding keys.
  The attention report raises lost keys and inactive holders at
  high severity.
- `key-audit` reconciles a physical key-cabinet count against the
  register: available keys missing from the count, unknown codes,
  and counted keys the register believes are issued or lost are all
  discrepancies.
- Key codes, alarm combinations and safe combinations are never
  stored. Key labels reveal what a key opens, so they never export
  as a CSV register.
