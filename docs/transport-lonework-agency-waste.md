# Client transport, lone working, agency interpreters, confidential waste

Operations only. None of these subsystems assesses any case, gives
legal advice, or records why a client needs help beyond an
administrative reason that never exports.

## Client transport vouchers

A batch (`transport-batch-add`) is a stock of prepaid vouchers (bus,
train, taxi) with a face value, quantity, purchase date and expiry.
Stock is derived: remaining is quantity minus every voucher ever
issued from the batch, so vouchers cannot be over-issued. Issuing
(`transport-issue`) names the client, the issuing staff member and
optionally a matter that must belong to that client; a client cannot
hold two outstanding vouchers from the same batch. Vouchers inherit
the batch expiry unless a shorter one is given, and resolve
(`transport-resolve`) as redeemed, expired, cancelled or lost.
`transport-expire-sweep` expires outstanding vouchers past expiry in
one pass. A batch closes only with no outstanding vouchers.
`report-transport` shows outstanding count and face value, redeemed
value, past-expiry vouchers not yet swept, and low-stock batches
(two or fewer remaining). Issue reasons never export as CSV and
never appear in report entries.

## Lone working

A session (`lone-work-plan`) is planned work away from the office
with a named buddy who is never the worker, a location detail, a
start and an expected-back time (timezone-aware, at most the clinic's own --max-session-hours).
A staff member cannot hold overlapping planned or active sessions.
`lone-work-start` begins the session; `lone-work-checkin` records a
check-in and may extend the expected return; `lone-work-complete`
records the worker back safe; only planned sessions can cancel.
When a session is past its expected return, the buddy (or a
supervisor/coordinator) escalates with `lone-work-escalate`.
`report-lone-work` lists active, overdue and overdue-unescalated
sessions with minutes overdue. Location details, check-in notes and
cancel reasons never export as CSV.

## Agency interpreters

An agency (`agency-add`) declares the languages and modes it covers
and an hourly rate. A booking request (`agency-booking-request`) is
refused when the agency does not cover the language or mode; the
estimated cost is whole billable hours (one-hour minimum) at the
agency rate, snapshotted at request time. Confirmation
(`agency-booking-confirm`) records the interpreter name and
confirmation reference and refuses overlaps with the agency's other
confirmed bookings. Bookings resolve as completed, cancelled or
no-show. `report-agency-interpreters` shows bookings by language,
unconfirmed bookings starting within 48 hours, past bookings with
no outcome, committed cost and the no-show rate. Agency contacts,
interpreter names, confirmation references and cancel reasons never
export as CSV.

## Confidential waste

A bin (`waste-bin-add`) has a code, location and capacity;
`waste-bin-fill` records the fill level, and a bin at or over the
clinic's own full percent needs collection until one is scheduled.
That percent has no external source, so `report-waste` requires
`--full-percent` and `waste-bin-list` accepts it optionally;
without one, fullness is not assessed instead of judged against
an invented number. Attention and health counts surface only bins
at 100%, full by definition. Scheduling
(`waste-collection-schedule`) refuses a second live collection for
the same bin. Recording a collection (`waste-collection-record`)
as collected requires a witnessing staff member and a certificate
reference, empties the bin and stamps the last-emptied date; missed
collections stay visible. `report-waste` shows full bins, bins
needing collection, overdue collections and total collected weight.
Bin locations and certificate references never export as CSV and
never appear in report entries.
