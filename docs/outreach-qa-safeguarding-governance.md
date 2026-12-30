# Outreach, QA, safeguarding, and governance

Round 5 adds the clinic's outward-facing and oversight operations.
Everything here is administrative record-keeping: no command assesses
a case, gives advice, or judges professional work.

## Outreach locations and mobile-clinic visits

`outreach-location-add` records a venue (kind, area, capacity,
step-free access, hearing loop, optional partner). Names are unique
after normalisation, so "Riverside Hall" cannot be entered twice.

`outreach-visit-schedule` plans one trip: location, time window,
optional linked clinic session, lead and driver, vehicle, travel
minutes, expected attendance, equipment, and the clinic's own
`--max-visit-hours` limit (required, never invented). Scheduling refuses:

- expected attendance above venue capacity;
- overlapping visits at the same location or with the same vehicle;
- lead/driver already on another visit, appointment, or session
  (the linked session itself is excluded, so the session lead can
  also lead the visit).

Visits move `planned -> confirmed -> completed` (actual attendance
required, mileage optional) or `-> cancelled` with a reason.
`report-outreach` shows upcoming visits, open visits left behind
their end time, attendance/mileage by area, and active venues not
visited in 90 days. A venue with open visits cannot be deactivated.

## QA case-file reviews

`qa-review-schedule` opens an independent review of a matter file:
the reviewer must not be the matter lead, and a matter can have only
one open review. The checklist is administrative file hygiene —
identity recorded, conflict check present, documents filed, deadlines
current, communications logged, interpreter needs recorded,
supervision noted, closure paperwork, retention category.

`qa-review-item` records `pass`, `fail`, or `not_applicable` per
item. `qa-review-complete` refuses while items are pending; any
failure requires at least one corrective action
(`qa-action-add`, owner + due date) and moves the review to
`action_required`. `qa-review-close` refuses while actions are open.
`report-qa` gives the pass rate, overdue reviews and actions,
below-standard counts by issue area, and open matters never reviewed.

## Safeguarding incidents (restricted)

`safeguarding-log` records that a concern was raised: category,
severity, summary, immediate administrative action, and optional
links to a matter, outreach location, or session. Each incident gets
a reference (`SG-YYYY-NNNN`). Severity and the response due date are
required on every log: they come from the clinic's own safeguarding
policy, and the program invents neither a severity nor a response
window.

Access is restricted by design:

- every read or change requires `--as-staff-id` naming an active
  supervisor or coordinator; other roles are refused;
- viewing and listing are written to the audit log (without summary
  text);
- `report-safeguarding` emits aggregate counts only — no summaries,
  references, or per-person categories — so it is safe for board and
  funder reporting;
- metrics expose only the open-incident count.

Lifecycle: `reported -> triaged -> investigating -> action_plan ->
closed`. Triage requires an authorised owner. Closing requires an
outcome; `referred_external` requires the external referral date.

This is a routing and accountability log. It does not assess risk,
investigate, or replace the clinic's safeguarding policy or any
statutory reporting duty.

## Board and governance

`board-member-add` records trustees and officers; chair, treasurer,
and secretary can each be held by only one active member, and term
end dates drive expiry flags in `board-member-list` and
`report-governance`.

`governance-meeting-schedule` refuses a quorum larger than the active
board and overlapping meetings. `governance-attendance` records
present/apologies/absent and conflict-of-interest declarations (a
declared conflict requires a note). A meeting can be marked `held`
only when present members meet quorum; minutes move
`pending -> drafted -> approved`.

`governance-decision-add` records decisions only from held meetings;
approved decisions require an owner (staff or board member) and may
carry a due date. `governance-decision-list --overdue-as-of` is the
decisions register's overdue view, and `report-governance` surfaces
overdue decisions, expiring/expired terms, upcoming meetings, and
unapproved minutes.

## Attention report

`report-attention` now also surfaces overdue outreach visits, overdue
QA actions and reviews, overdue/unassigned safeguarding incidents
(counts only), overdue board decisions, expired board terms, and
unapproved minutes, severity-ordered with the existing items.
