# Absence cover, correspondence, policies, procurement

Operations only. These registers coordinate clinic work: who covers
while a colleague is away, how correspondence is handled, which
version of a clinic procedure is current, and what the clinic has
committed to spend with suppliers. None of them records the substance
of legal advice.

## Staff absence and cover

`absence-request` records a coarse kind (`annual`, `sick`, `training`,
`conference`, `other`) and a date window; no medical detail is stored,
and the CSV register omits the kind. Overlapping requested/approved
absences for the same person are refused, as is cover by someone who
is themselves approved absent in the window.

`absence-decide` is a management decision by a named supervisor or
coordinator, never the requester; declining requires a note.
Approval requires `--cover-required-days`, the clinic's own cover
threshold: an absence longer than that many days needs named cover
before approval when the absent colleague leads open matters or has
deadlines in the window. The program invents no threshold, and
declining needs none. Each absence detail carries its impact: open matters led,
pending deadlines in the window, and scheduled appointments.

`handover-add` attaches checklist items (optionally to a matter);
`handover-resolve` completes or waives them with evidence. An approved
absence can only be completed after its end date and once every
handover item is resolved. `report-absence` shows who is currently
away, the next 30 days, uncovered absences, overdue handover items,
approved days by kind, and cover load.

## Correspondence log

`correspondence-add` logs inbound or outbound items (post, email,
phone message, hand delivered) with counterparty, subject, an optional
unique reference, matter/person links, an assignee and a response due
date. Restricted items must be linked to a matter. Subjects and
counterparties never leave in the CSV register export; it carries
metadata only.

Inbound items move `logged -> assigned -> responded` (or
`closed_no_response`), then `filed`; outbound items move
`logged -> awaiting_response -> responded/closed_no_response`, then
`filed`, or straight to `filed` when no reply is expected. Responding
or closing requires a note saying how it was answered or why none was
needed. `report-correspondence` surfaces overdue responses, inbound
items unassigned for over three days, counts by status/channel, and
the median inbound response time.

## Policy register

A policy is tracked by code and version (`OPS-01` v`2.0`) with a named
owner. Drafts are submitted for review and approved by a supervisor or
coordinator who is never the owner; approval requires an effective
date and a review due date after it. Approving a new version of a code
supersedes the previously active version automatically, and only the
active version collects staff acknowledgements
(`policy-acknowledge`, one per staff member, not before the effective
date). `policy-review` records a completed review and the next due
date; `policy-retire` requires a reason. `report-policies` shows
review-overdue and due-soon policies and acknowledgement coverage
against active staff, naming outstanding staff ids.

## Suppliers, contracts, orders, invoices

Suppliers are unique by normalised name and move
`active <-> paused -> ended`; ending is blocked while purchase orders
are open or contracts are active. Contracts carry start/end dates, a
notice period and an annual value in integer cents; the notice
deadline is derived (`ends_on` minus `notice_days`). Giving notice
after that deadline, or ending early, requires a note recording the
supplier's agreement. Auto-renewing contracts past their notice
deadline are flagged in the report and the attention list.

Purchase orders are raised against active suppliers (optionally under
an active contract of the same supplier) and approved by someone other
than the requester. Invoices match against approved orders: references
are unique per supplier, and cumulative invoicing beyond the order
value requires a variance note. An invoice is approved by someone
other than the order requester before payment, and can be disputed
with a note and returned. `report-procurement` totals committed unpaid
spend, unpaid/overdue/disputed invoices, contract notice posture, and
paid spend by category. All money is integer cents.
