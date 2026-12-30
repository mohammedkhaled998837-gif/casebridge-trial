# Written translation, archive boxes, vehicle pool, adjustments

Operations only. These registers coordinate clinic logistics; none
of them records document contents, gives legal advice, or decides
anything about a case.

## Written translation jobs

A job (`translation-job-add`) records a document described by kind
(letter, form, leaflet, report, certificate), source and target
languages (which must differ), word count, quoted cost and due
date. It moves `requested` -> `in_progress` -> `delivered` ->
`checked`, or is cancelled with a reason while open. The checker
(`translation-job-check`) cannot be the staff member who requested
the job, so a second pair of eyes confirms the returned document is
complete. Cost per word is derived from actual cost and word count
and is absent, not zero, when either is unknown. `report-translation`
surfaces overdue and awaiting-check jobs and cost by language pair.
Job notes and cancel reasons never export as a CSV register.

## Archive boxes

Closed files are sealed in boxes (`archive-box-add`) described by
contents class and file count, never by client name, with a
retention review date after the sealing date. A box is retrieved
one open retrieval at a time (`archive-retrieval-request`, then
record `received` / `returned` / `cancelled`); while out, its status
says `retrieved` and an overdue return is surfaced. Destruction
(`archive-box-destroy`) is refused while the box is out, under legal
hold (`archive-box-hold`), or before its retention review date, and
requires the supplier's destruction reference. Box locations and
destruction references never export.

## Vehicle pool

Vehicles (`vehicle-add`) carry seats, fuel kind, odometer and
service/inspection/insurance due dates. Bookings (`vehicle-book`)
name a driver, refuse overlaps for one vehicle, and are refused
when the vehicle is in maintenance or retired, has an open critical
defect, or its inspection or insurance was due before the booking
date. Completing a booking records odometer readings either side;
distance is derived, readings never run backwards, and the vehicle
odometer advances. A critical defect (`vehicle-defect-report`) takes
the vehicle into maintenance until resolved. Registrations and
defect descriptions never export.

## Reasonable adjustments

An adjustment (`adjustment-add`) names exactly one subject, a person
or a staff member, a kind (communication, physical access,
appointment, document format, support person, other) and the agreed
detail. Agreement (`adjustment-decide`) requires a review date;
declining requires a note. Reviews (`adjustment-review`) record
continue, change or end, with the next review date required unless
ending. An agreed adjustment past its review date is surfaced in
`report-adjustments` and the attention report rather than lapsing
silently. Adjustment detail can reveal health information, so it
never exports as a CSV register, never appears in report entries and
never enters audit details.
