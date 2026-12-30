# Commercial ovens, ice machines, stairlifts and window cradles

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Commercial ovens

Each commercial oven states its tray count, minimum oven
temperature and maximum temperature deviation; the next test due
date is derived from the last recorded test. A failed outcome,
oven temperature below the stated minimum, temperature deviation
above the stated ceiling, a failed thermostat or a failed door
seal takes the oven out of service until a later passing test
returns it. A pass requires both measures within their limits
and the thermostat, door seal and display all sound. A failed
display alone keeps it in use but is reported. The report totals
the trays actually in use.

```bash
casebridge commercial-oven-add --code OVEN-1 --trays 12
casebridge commercial-oven-test 1 --tested-by-staff-id 1 \
  --outcome advisory --display-failed \
  --defects-detail "display blank"
casebridge report-commercial-ovens
```

## Ice machines

Each ice machine states its daily output, minimum daily output
and maximum scale buildup; the next test due date is derived
from the last recorded test. A failed outcome, output below the
stated minimum, scale buildup above the stated ceiling, a failed
compressor or a failed condenser takes the machine out of
service until a later passing test returns it. A failed display
alone keeps it in use but is reported. The report totals the
daily output actually in use.

```bash
casebridge ice-machine-add --code ICE-1 --output-kg-per-day 80
casebridge ice-machine-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-ice-machines
```

## Stairlifts

Each stairlift states its capacity, maximum travel time and
maximum damaged parts; the next test due date is derived from
the last recorded test. A failed outcome, travel time above the
stated ceiling, damaged parts above the stated ceiling, a failed
brake or a failed safety sensor takes the stairlift out of
service until a later passing test returns it. A failed call
button alone keeps it in use but is reported. The report totals
the capacity actually in use.

```bash
casebridge stairlift-add --code STAIR-1 --capacity-kg 150
casebridge stairlift-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-stairlifts
```

## Window cradles

Each window cradle states its platform length, minimum load test
and maximum damaged wire strands; the next test due date is
derived from the last recorded test. A failed outcome, a load
test below the stated minimum, damaged strands above the stated
ceiling, a failed brake or a failed overspeed governor takes
the cradle out of service until a later passing test returns
it. A failed beacon alone keeps it in use but is reported. The
report totals the platform length actually in use.

```bash
casebridge window-cradle-add --code CRADLE-1
casebridge window-cradle-test 1 --tested-by-staff-id 1 \
  --outcome advisory --damaged-strands 9 \
  --defects-detail "wire rope strands broken"
casebridge report-window-cradles
```
