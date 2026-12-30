# PAT testing, reminders, parking, library

Operations only. These registers coordinate electrical appliance
testing, appointment reminder attempts, parking permits and the
resource library; none of them records case content or gives legal
advice, and the reminder register never sends anything itself.

## PAT testing

`pat-appliance-add` registers appliances with a test interval; an
appliance never tested is overdue from the start. A failed
`pat-test` takes the appliance out of service in the same
transaction and must name the fault; only a later pass (with the
fault remedied when one is recorded) returns it to service, and the
next due date is derived from the test date plus the interval.
Tests cannot be backdated before the previous test.
`pat-appliance-retire` retires with a reason. `report-pat` shows
overdue, out-of-service and due-soon appliances. Location detail
and fault text never appear in lists, reports or CSV exports.

## Appointment reminders

`reminder-add` schedules a reminder against a live appointment, on
a stated channel, language and consent basis, no later than the
appointment day; a duplicate channel/day reminder is refused.
Staff record each attempt with `reminder-attempt`: a delivered
attempt marks the reminder sent, undelivered attempts reaching
the clinic-chosen `--max-attempts` limit (or a wrong contact)
mark it failed, and only a sent reminder can be
confirmed with `reminder-confirm`. `reminder-cancel` requires a
note. `report-reminders` shows overdue, due-today, unconfirmed and
failed reminders with per-channel delivery rates. Contact detail,
message detail and attempt detail never appear in lists, reports
or CSV exports.

## Parking

`parking-bay-add` registers bays by code and kind.
`parking-permit-add` grants one bay to one holder for a stated
date range: staff permits name an active staff member, other
holders are named, overlapping active permits for the same bay are
refused, and permits on out-of-service bays are refused.
`parking-permit-revoke` requires a reason and frees the bay.
A bay with live permits cannot be taken out of service.
`report-parking` shows free bays (including accessible), live,
expiring and expired permits. Holder names, vehicle registrations
and location detail never appear in lists, reports or CSV exports.

## Resource library

`library-item-add` states total copies and loan period; available
copies are always derived as copies minus outstanding loans, never
typed in. `library-loan` derives the due date from the loan date
and refuses loaning beyond availability or withdrawn items.
`library-return` records condition and derived days late.
`library-lost` shrinks total copies so availability stays honest.
An item with outstanding loans cannot be withdrawn.
`report-library` shows availability, outstanding and overdue
loans. Shelf detail never appears in reports or CSV exports.
