# Donations, timesheets, disbursements, IT access

Round 14 adds four operational registers. All money is integer cents,
every mutation needs `--actor` and writes an audit entry, and none of
these subsystems makes a professional judgement: donations do not
calculate tax relief, timesheets do not calculate pay, disbursements
do not assess recoverability, and the IT register never stores
passwords or secrets.

## Donations and fundraising

- Appeals (`appeal-add`) start as drafts; donations and pledges need
  an active appeal. Closing an appeal is blocked by pending donations,
  and closing with active pledges needs a recorded note. A restricted
  appeal forces every donation to it to be restricted.
- Donors (`donor-add`) are deduplicated by normalised name. Consent to
  contact needs a contact; an anonymous donor cannot consent.
  `donor-transition --status do_not_contact` withdraws consent and
  drops the contact. Archiving is blocked by active pledges.
- `donor-merge` moves donations and pledges from a duplicate record
  to the survivor and archives the source. Consent is never widened:
  if either record said do-not-contact, the survivor does.
- Donations (`donation-record`) may be anonymous (no donor), pending,
  or received. A gift-aid declaration needs an identified,
  non-anonymous donor; Casebridge records the declaration only.
  References are unique. Refunds and failures need a reason.
- Thanking is tracked (`donation-thank`); how quickly a donor
  should be thanked is the clinic's own choice, stated as
  `--thank-target-days` on `report-donations` (required) and
  `donation-list` (optional). Without a stated target an unthanked
  gift is not assessed, never judged against an invented number;
  the attention list surfaces the unthanked count only.
- Pledges (`pledge-add`) recur weekly/monthly/quarterly/annual.
  Recording a received donation against a pledge advances the next
  due date and instalment count, completing the pledge at its total.
  Overdue instalments are reported; nothing is chased automatically.
- `report-donations` aggregates received/pending/refunded cents,
  restriction and method breakdowns, anonymous and gift-aid-declared
  totals, appeal progress, unthanked gifts and overdue pledges.
  Donor names and contacts never appear in CSV exports.

## Timesheets

- One sheet per staff member per Monday-start week
  (`timesheet-create`), with the clinic's contracted minutes.
- Entries (`timesheet-entry-add`) sit inside the week, split by
  category and optionally linked to a matter. A day caps at 16
  recorded hours and a week at 80. Entries change only while the
  sheet is draft or rejected.
- `timesheet-copy-week` copies another week's entries into an empty
  sheet for the same staff member, day-shifted, for stable patterns.
- Submission needs at least one minute. Approval
  (`timesheet-decide`) is by a supervisor or coordinator, never the
  staff member; rejection needs a note and reopens the sheet.
- `timesheet-lock` freezes an approved sheet for payroll preparation.
  Overtime is recorded minutes beyond contracted minutes; pay itself
  is never calculated.
- `report-timesheets` shows, for a week, who has no sheet, what
  awaits a decision, approved minutes and overtime, category totals
  and approved minutes per matter.

## Disbursements and client expenses

- A disbursement (`disbursement-request`) is a case cost: court fees,
  experts, interpreters, records, travel. Costs on a closed matter
  need an explanatory note.
- Approval (`disbursement-decide`) is never by the requester; amounts
  over 50,000 cents need a supervisor or coordinator. Only approved
  items can be paid.
- Recovery (`disbursement-recovery`) records money actually received
  back, in part or in full, never more than the amount paid.
  Outstanding amounts past their recovery date surface as overdue.
- Write-offs (`disbursement-write-off`) need a supervisor/coordinator
  who is not the requester, with a recorded reason.
- Each recovery and write-off is a dated movement, so an
  `--as-of` report for an earlier month still shows that month
  as it stood: a recovery or write-off dated in April does not
  change March's recovered, written-off or outstanding totals,
  and several partial recoveries each count from their own day.
- Client expense claims (`expense-claim-submit`) reimburse travel,
  food, childcare and similar costs of taking part. Claims over
  2,500 cents need a receipt reference or a note. A claim linked to a
  matter must belong to that matter's person. Approval and payment
  follow the same segregation and threshold rules.
- `matter-costs` summarises one matter; `report-disbursements`
  aggregates commitments by category and matter, recovery posture and
  stale expense claims. Descriptions, payees and receipt references
  never appear in CSV exports.

## IT systems and access

- Systems (`it-system-add`) record vendor, category, owner,
  criticality, licence seats, renewal date and annual cost. A
  critical system needs a named owner. Names are deduplicated.
- Grants (`access-grant`) are one active grant per staff member per
  system, capped by licence seats when seats are set. Admin access
  needs a named grantor who is a supervisor or coordinator, and
  nobody grants themselves access. Grants may carry an expiry date;
  `access-expire` marks lapsed grants expired.
- `access-deprovision` revokes every live grant a staff member holds
  in one audited sweep — the leaver process. Grants still held by
  inactive staff are flagged high in the attention list.
- Access reviews (`access-review-create`) snapshot live grants; the
  reviewer cannot be the system owner, and one review per system may
  be open. Each item is kept or revoked (revoke needs a note);
  completing the review applies the revocations and stamps the
  system's last-review date. Reviews fall due on the system's review
  interval.
- Licence renewal (`it-system-renew`) moves the renewal date forward
  and refuses seat counts below live grants. Retiring a system is
  blocked by live grants and open reviews, so access cannot outlive
  the system record.
- `report-it-access --renewal-window-days N` aggregates renewal and
  review posture, seat use, admin and inactive-staff grants, and
  annual cost. The renewal window is the clinic's own choice and is
  required; an overdue licence is a fact and needs no window.

## Schema

- Schema v15; v1–v14 export bundles still import with the new tables
  defaulted empty.
