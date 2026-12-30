# Fire safety, cleaning, helpdesk, PPE

Operations only. These registers coordinate the building, internal
IT requests and protective equipment; none of them records case
content or gives legal advice.

## Fire safety

`fire-equipment-add` registers extinguishers, alarm panels, call
points, emergency lights, fire blankets and detectors with a check
interval and optional service due date. A failed `fire-check` takes
the item out of service in the same transaction and must name the
fault; a pass with a fault must record it remedied, and only a
later pass returns the item to service. `fire-drill-record` records
evacuation time and participants: a satisfactory drill closes
immediately, while a drill with issues stays open with a follow-up
due date until `fire-drill-close`. `report-fire` shows check- and
service-overdue equipment, open and overdue drill follow-ups,
premises without a recent drill, and average evacuation time.
Location detail, fault text and drill issues never export or appear
in reports.

## Cleaning

`cleaning-schedule-add` states frequency, optional weekday,
expected minutes, premises and optional supplier. A
`cleaning-visit-schedule` visit is created once per schedule per
day (and must fall on the schedule weekday when one is set), then
`cleaning-visit-outcome` records it completed (actual minutes and
quality; a quality fail must describe the issue), missed (with a
reason) or cancelled. Outcomes cannot be rewritten.
`cleaning-issue-report` / `cleaning-issue-resolve` track issues by
category and severity. `report-cleaning` derives completion and
quality pass rates, average actual minutes, overdue scheduled
visits and open issues. Cleaner names, areas and issue/resolution
detail never export or appear in reports.

## Helpdesk

`helpdesk-ticket-add` raises an internal IT ticket reported by
staff, optionally against a registered IT system. Category, priority
and the response due date are required on every ticket: they are the
clinic's own choices, and no SLA table is invented for them. Tickets move open → in_progress/waiting →
resolved → closed via `helpdesk-status`; resolving requires an
assignee and a resolution, cancelling requires a note, and a
resolved ticket can be reopened, which clears its resolution.
`helpdesk-escalate` raises priority to a new due date the clinic
states, which must not be later than the current one. `helpdesk-update` is an append-only log. `report-helpdesk`
shows overdue and unassigned tickets, open tickets by category and
priority, average resolution days and resolutions within SLA.
Subject, detail, resolution and update bodies never export or
appear in reports.

## PPE

`ppe-item-add` registers gloves, masks, aprons, eye protection,
hi-vis and ear defenders with total stock, reorder level and
optional expiry. Available quantity is always derived as stock
minus outstanding issues. `ppe-issue` refuses more than is
available, expired stock and retired items; `ppe-return` refuses
more than was issued; `ppe-write-off` writes outstanding units off
as consumed and shrinks total stock. `ppe-restock` adds stock and
`ppe-item-retire` refuses while units are outstanding.
`report-ppe` shows below-reorder, expired and expiring-soon items
and outstanding issues. Storage location never exports or appears
in reports.
