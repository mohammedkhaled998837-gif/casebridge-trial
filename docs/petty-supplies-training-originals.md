# Petty cash, supplies, training bookings, original documents

Operations only. None of these subsystems records client money, awards
CPD credit, or assesses any case.

## Petty cash

A float (`petty-float-add`) is small office cash held by a named
custodian up to a limit. Transactions (`petty-transaction`) are
top-ups, spends and refunds; the balance is derived from recorded
transactions, a spend cannot take the float below zero, and a top-up
cannot take it above its limit. Spends require a description.
`petty-reconcile` is an independent count by someone other than the
custodian: the expected balance is snapshotted and any variance stays
visible until `petty-variance-resolve` records a resolution note. A
float closes (`petty-float-close`) only when empty with no unresolved
variance. `report-petty` shows balances, spend by category, spends
without receipts, stale reconciliations against the clinic's own
required `--reconcile-stale-days` target (never invented; a float
never reconciled is listed as a fact) and unresolved variances. Descriptions and receipt references never export as CSV.

## Supplies

Supply items (`supply-item-add`) are consumables with a reorder level
and target level. Stock is derived from movements
(`supply-movement`): receipts add, issues and write-offs subtract,
adjustments are signed and require a reason. An issue can never drive
stock below zero. `supply-count` snapshots expected stock against a
physical count; resolving a variance (`supply-count-resolve`) records
the correcting adjustment so derived stock matches the shelf.
`report-supplies` lists items at or below reorder level with a
suggested order quantity, out-of-stock items, unresolved count
variances, and days of stock left at the last-30-days issue rate.
Movement reasons and supplier references never export as CSV.

## Training bookings

External courses (`training-course-add`) carry provider, dates,
capacity, cost per place and advertised CPD minutes. Bookings
(`training-book`) fill places in order and overflow to a FIFO
waitlist; the same staff member cannot hold two live bookings on one
course or be booked on overlapping courses. Cancelling a booked place
promotes the longest-waiting staff member. Attendance
(`training-attendance`) resolves booked places to attended or no-show
once the course has started; a course completes only with no
unresolved bookings and cannot cancel after recorded attendance.
Attendance here does not award CPD credit — verified CPD activities
are recorded separately. `report-training` shows fill rates,
waitlists, no-show rate, past courses with unresolved bookings and
committed cost.

## Original documents

Clients' original documents (`original-register`) are registered with
a reference, kind, storage location and due-return date, linked to a
matter or a person. Every movement is a custody event by a named
staff member: received, moved (`original-move`), returned
(`original-return`), lost (`original-lost`, supervisor or coordinator
only) and found (`original-found`). Return requires a recorded
identity check and who it was returned to. `report-originals` lists
held originals by kind, overdue returns, lost originals and originals
held over 90 days. Descriptions, storage locations and returned-to
names never export as CSV and never appear in report entries or audit
details.
