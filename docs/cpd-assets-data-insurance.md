# CPD, assets, data protection, insurance

Round-13 subsystems. All are operations records: Casebridge tracks
what the clinic decided and when things fall due; it does not certify
professional competence, decide data-protection exemptions or
notifiability, or advise on adequacy of insurance cover.

## Staff CPD (`cpd-*`, `report-cpd`)

- A **requirement** is a clinic-set target: minutes of verified
  development for one staff role over a period. Two active
  requirements for the same role cannot overlap.
- An **activity** counts towards a requirement only when linked to
  it, so the same hour cannot satisfy two requirements. The activity
  date must fall inside the period and the staff member's role must
  match.
- **Verification** is by a supervisor or coordinator, never the staff
  member, and needs an evidence reference on the activity. Rejection
  needs a note. Duplicate sessions (same staff, title, date, minutes)
  are refused.
- **Goals** are development objectives with a supervisor (never the
  staff member); achieving or dropping one needs evidence or a
  reason.
- `report-cpd` shows per-staff verified/pending/remaining minutes,
  who is unmet (including after the period ends), pending
  verifications, overdue goals and verified minutes by category.

## Equipment assets (`asset-*`, `report-assets`)

- Assets carry a unique tag, category, location, custodian, condition,
  purchase value (integer cents), warranty and service dates.
- Custody is an event log: registered, assigned, returned, repair
  started/completed, serviced, lost, found, disposed. An assigned
  asset must be returned before reassignment or disposal.
- **Disposal** needs a supervisor/coordinator approver who is not the
  custodian, plus a note. Marking an asset lost also needs a note.
- Servicing records the date and next due date and returns a repaired
  asset to stock. Service-overdue and warranty-expiring flags are
  derived at read time.
- A **stocktake** (`asset-audit-create`) snapshots every live
  (non-disposed) asset. Each item is checked seen, missing or damaged
  (damaged needs a note); the audit cannot complete with unchecked
  items, and missing/damaged items are reported as discrepancies
  rather than written off silently.
- Serial numbers never appear in the CSV register export.

## Data protection (`data-*`, `report-data-protection`)

- **Rights requests** (access, erasure, rectification, restriction,
  portability, objection) get a reference (`DP-0001` unless supplied)
  and a due date 30 days after receipt by default.
- Completion requires recorded **identity verification** (method and
  date) and an outcome note. Refusal also needs an outcome note.
- An **extension** (up to 60 days total, with a reason) must be
  recorded before the current deadline; late extensions are refused.
- **Breaches** record category, severity, people affected and a
  regulator deadline three days after discovery. Containment needs a
  note; the `notified` state needs the regulator notification date;
  closing needs a root cause, no open follow-up actions, and — for
  high/critical severity — a recorded regulator notification.
- Breach summaries, containment notes and root causes are restricted:
  listings, the attention report, audit details and CSV exports carry
  metadata only. Requester names, identity methods and outcome notes
  likewise never export as a CSV register.

## Insurance (`insurance-*`, `report-insurance`)

- Policies record insurer, reference, cover type, period, premium,
  excess and coverage limit in integer cents, and a renewal notice
  window. One active policy per cover type may cover a period;
  activating a renewal supersedes the policy it replaces when they
  overlap.
- `insurance-policy-renew` drafts a renewal inheriting insurer, cover
  type, excess, coverage, notice window and owner.
- A policy lapses after its end date (early lapse needs a note) and
  cannot be cancelled with open claims.
- **Claims** must have an incident date inside the policy period and
  a reference unique to the policy. Approval/decline need a decision
  note; settlement needs an amount and cannot exceed the coverage
  limit. Claims at or below the excess are flagged, and open claims
  older than 30 days are reported stale.
- `report-insurance` lists coverage gaps against the expected cover
  types (professional indemnity, public liability, employers'
  liability), renewals due inside their notice window, expired
  policies still marked active, and claimed/settled totals. The
  attention report only nags about gaps once the register is in use.

## Cross-cutting

- Schema v14; v1–v13 export bundles still import with the new tables
  defaulted empty.
- Health counts, Prometheus gauges, the attention report and CSV
  register exports cover all four subsystems (metadata-only where
  noted above).
