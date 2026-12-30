# Fire extinguishers, water heaters, tail lifts and extraction hoods

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Fire extinguishers

Each extinguisher system states its capacity, minimum head
pressure and maximum damaged parts; the next test due date is
derived from the last recorded test. A failed outcome, a pressure
below the stated minimum, damaged parts above the stated
ceiling, a failed hose or a failed nozzle takes the system
out of service until a later passing test returns it. A pass
requires both measures within their limits and the pump, alarm
valve and gauge all sound. A failed gauge alone keeps it in use
but is reported. The report totals the capacity actually
in use.

```bash
casebridge fire-extinguisher-add --code EXT-1 --capacity-kg 9
casebridge fire-extinguisher-test 1 --tested-by-staff-id 1 \
  --outcome advisory --gauge-failed \
  --defects-detail "gauge stuck"
casebridge report-fire-extinguishers
```

## Water heaters

Each water heater states its capacity, minimum stored temperature and
maximum outlet temperature (both in tenths of a mg/L); the next
test due date is derived from the last recorded test. A failed
outcome, stored temperature below the stated minimum, combined
outlet temperature above the stated ceiling, a failed thermostat or
a failed relief valve takes the plant out of service until a
later passing test returns it. A failed gauge alone keeps it in
use but is reported. The report totals the capacity actually
in use.

```bash
casebridge water-heater-add --code HEAT-1 --capacity-litres 300
casebridge water-heater-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-water-heaters
```

## Tail lifts

Each tail lift states its rated capacity and maximum
damaged parts; the next test due date is derived from the last
recorded test. A failed outcome, a load test below rated
capacity, damaged parts above the stated ceiling, a failed
hydraulic or a failed safety bar takes the tower out of
service until a later passing test returns it. A failed beacon
alone keeps it in use but is reported. The report totals the
rated capacity actually in use.

```bash
casebridge tail-lift-add --code TAIL-1 --rated-capacity-kg 600
casebridge tail-lift-test 1 --tested-by-staff-id 1 \
  --outcome pass --load-test-kg 600
casebridge report-tail-lifts
```

## Extraction hoods

Each extraction hood states its rated current, minimum face velocity
resistance and maximum blocked filter; the next test due date is
derived from the last recorded test. A failed outcome,
face velocity below the stated minimum, blocked filter above the
stated ceiling, a failed fan or a failed damper
takes the set out of service until a later passing test returns
it. A failed light alone keeps it in use but is reported. The
report totals the rated current actually in use.

```bash
casebridge extraction-hood-add --code HOOD-1 --hood-width-mm 200
casebridge extraction-hood-test 1 --tested-by-staff-id 1 \
  --outcome advisory --blocked-filter-pct 2 \
  --defects-detail "cable sheath cut"
casebridge report-extraction-hoods
```
