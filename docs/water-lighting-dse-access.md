# Water safety, emergency lighting, DSE, access equipment

Operations only. These registers coordinate premises safety checks
and workstation assessments; none of them records case content or
gives legal advice.

## Water safety

`water-outlet-add` registers hot taps, cold taps, showers and tanks
with a flush interval; an outlet never flushed is overdue from the
start. `water-check` records how long the outlet was flushed and an
optional temperature in tenths of a degree Celsius. The verdict is
derived: a flush under the clinic's stated `--minimum-flush-minutes` cannot pass, hot outlets must
reach 50.0C and cold outlets must stay at or below 20.0C. A failed
check must name the action taken and takes the outlet out of service
until a passing check returns it. The next flush due date is derived
from the last flush plus the interval. `report-water` shows overdue,
out-of-service, due-soon and never-flushed outlets. Location detail
and action text never appear in reports or CSV exports.

## Emergency lighting

`emergency-light-add` registers lights with a rated duration in
minutes. `emergency-light-test` records functional or duration
tests: a duration test only passes when the light actually ran for
at least its rated minutes, and a functional test passes when the
lamp lit. A failed test must name the fault and takes the light out
of service; a passing test that records a fault must record it
remedied. The next test due date is derived from the last test plus the
clinic's own stated interval (`--test-interval-days` on
`emergency-light-list` and `report-emergency-lighting`; no interval
is assumed). `report-emergency-lighting` shows overdue,
out-of-service, due-soon and never-tested lights.

## Display screen equipment

`dse-assessment-add` records who assessed whose workstation; an
assessment cannot be carried out by the same person, and the review
due date is derived from the assessment plus the review interval
stated on it (`--review-interval-days`; no interval is assumed). `dse-action-add`
raises actions with an owner and due date; actions are completed or
cancelled with a reason, and late completion reports days late.
`report-dse` names staff never assessed, reviews overdue or due
soon, and open or overdue actions. Health detail never appears in
lists, reports or CSV exports.

## Access equipment

`access-equipment-add` registers ladders, step ladders, towers and
platforms with an inspection interval. A failed
`access-inspection` must name the defect and quarantines the
equipment until a passing inspection with the defect remedied
returns it to service. The next inspection due date is derived from
the last inspection plus the interval. `report-access` shows
overdue, quarantined, due-soon and never-inspected equipment, with
in-service counts by kind. Location detail and defect text never
appear in reports or CSV exports.
