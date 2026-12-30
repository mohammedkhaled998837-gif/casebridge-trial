# Fire doors, car park barriers, commercial dishwashers and laundry dryers

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Fire doors

Each fire door states its door width, maximum perimeter gap and
maximum damaged seals; the next test due date is derived from the
last recorded test. A failed outcome, a gap above the stated
ceiling, damaged seals above the stated ceiling, a failed closer
or a failed latch takes the door out of service until a later
passing test returns it. A pass requires both measures within
their limits and the closer, latch and signage all sound. Failed
signage alone keeps it in use but is reported. The report totals
the door width actually in use.

```bash
casebridge fire-door-add --code FDOOR-1 --door-width-mm 1000
casebridge fire-door-test 1 --tested-by-staff-id 1 \
  --outcome advisory --signage-failed \
  --defects-detail "sign missing"
casebridge report-fire-doors
```

## Car park barriers

Each car park barrier states its boom length, maximum closing
force and maximum damaged parts; the next test due date is derived
from the last recorded test. A failed outcome, closing force above
the stated ceiling, damaged parts above the stated ceiling, a
failed motor or a failed safety loop takes the barrier out of
service until a later passing test returns it. A failed beacon
alone keeps it in use but is reported. The report totals the boom
length actually in use.

```bash
casebridge car-park-barrier-add --code BAR-1 --boom-length-mm 5000
casebridge car-park-barrier-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-car-park-barriers
```

## Commercial dishwashers

Each commercial dishwasher states its racks per hour, minimum wash
temperature and maximum cycle time; the next test due date is
derived from the last recorded test. A failed outcome, wash
temperature below the stated minimum, cycle time above the stated
ceiling, a failed heater or a failed pump takes the machine out
of service until a later passing test returns it. A failed display
alone keeps it in use but is reported. The report totals the racks
per hour actually in use.

```bash
casebridge commercial-dishwasher-add --code DISH-1 --racks-per-hour 40
casebridge commercial-dishwasher-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-commercial-dishwashers
```

## Laundry dryers

Each laundry dryer states its capacity, maximum exhaust
temperature and maximum lint blockage; the next test due date is
derived from the last recorded test. A failed outcome, exhaust
temperature above the stated ceiling, lint blockage above the
stated ceiling, a failed drum or a failed overheat cutout takes
the dryer out of service until a later passing test returns it. A
failed display alone keeps it in use but is reported. The report
totals the capacity actually in use.

```bash
casebridge laundry-dryer-add --code DRY-1 --capacity-kg 15
casebridge laundry-dryer-test 1 --tested-by-staff-id 1 \
  --outcome advisory --lint-blockage-pct 60 \
  --defects-detail "lint trap blocked"
casebridge report-laundry-dryers
```
