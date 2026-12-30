# Overhead cranes, conveyor belts, roller shutters and waste compactors

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Overhead cranes

Each crane states its rated capacity and maximum rope wear; the
next test due date is derived from the last recorded test. A failed
outcome, a load test below rated capacity, rope wear above the
stated ceiling, a failed brake or a failed limit switch takes the
crane out of service until a later passing test returns it. A pass
requires the load test at or above rated capacity, rope wear
within the ceiling, and brake, limit switch and horn all sound. A
failed horn alone keeps it in use but is reported. The report
totals the rated capacity actually in use.

```bash
casebridge overhead-crane-add --code OC-1 --rated-capacity-kg 4000
casebridge overhead-crane-test 1 --tested-by-staff-id 1 \
  --outcome advisory --load-test-kg 4000 --horn-failed \
  --defects-detail "horn silent"
casebridge report-overhead-cranes
```

## Conveyor belts

Each conveyor states its rated throughput and maximum belt wear;
the next test due date is derived from the last recorded test. A
failed outcome, measured throughput below the rated throughput,
belt wear above the stated ceiling, a failed emergency stop or a
failed guard takes the conveyor out of service until a later
passing test returns it. Faulty belt tracking alone keeps it in
use but is reported. The report totals the rated throughput
actually in use.

```bash
casebridge conveyor-belt-add --code CB-1 --rated-throughput-kg-h 1500
casebridge conveyor-belt-test 1 --tested-by-staff-id 1 \
  --outcome pass --throughput-kg-h 1500
casebridge report-conveyor-belts
```

## Roller shutters

Each shutter states its opening size, maximum closing force and
damaged-slat allowance; the next test due date is derived from the
last recorded test. A failed outcome, closing force above the
stated ceiling, damaged slats above the allowance, a failed safety
edge or a failed brake takes the shutter out of service until a
later passing test returns it. A failed photocell alone keeps it
in use but is reported. The report totals the opening area
actually in use.

```bash
casebridge roller-shutter-add --code RS-1 --opening-width-cm 400
casebridge roller-shutter-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-roller-shutters
```

## Waste compactors

Each compactor states its rated capacity and maximum hydraulic
pressure; the next test due date is derived from the last recorded
test. A failed outcome, a load test below rated capacity,
hydraulic pressure above the stated ceiling, a failed interlock
or a failed ram takes the compactor out of service until a later
passing test returns it. A failed beacon alone keeps it in use
but is reported. The report totals the rated capacity actually in
use.

```bash
casebridge waste-compactor-add --code WC-1
casebridge waste-compactor-test 1 --tested-by-staff-id 1 \
  --outcome advisory --hydraulic-pressure-bar 260 \
  --defects-detail "pressure high"
casebridge report-waste-compactors
```
