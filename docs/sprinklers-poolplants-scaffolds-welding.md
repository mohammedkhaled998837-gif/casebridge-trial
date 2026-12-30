# Fire sprinklers, pool plants, scaffold towers and welding sets

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Fire sprinklers

Each sprinkler system states its protected area, minimum head
pressure and maximum obstructed heads; the next test due date is
derived from the last recorded test. A failed outcome, a pressure
below the stated minimum, obstructed heads above the stated
ceiling, a failed pump or a failed alarm valve takes the system
out of service until a later passing test returns it. A pass
requires both measures within their limits and the pump, alarm
valve and gauge all sound. A failed gauge alone keeps it in use
but is reported. The report totals the protected area actually
in use.

```bash
casebridge fire-sprinkler-add --code SPR-1 --protected-area-m2 1200
casebridge fire-sprinkler-test 1 --tested-by-staff-id 1 \
  --outcome advisory --gauge-failed \
  --defects-detail "gauge stuck"
casebridge report-fire-sprinklers
```

## Pool plants

Each pool plant states its pool volume, minimum free chlorine and
maximum combined chlorine (both in tenths of a mg/L); the next
test due date is derived from the last recorded test. A failed
outcome, free chlorine below the stated minimum, combined
chlorine above the stated ceiling, a failed circulation pump or
a failed dosing unit takes the plant out of service until a
later passing test returns it. A failed gauge alone keeps it in
use but is reported. The report totals the pool volume actually
in use.

```bash
casebridge pool-plant-add --code POOL-1 --pool-volume-m3 300
casebridge pool-plant-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-pool-plants
```

## Scaffold towers

Each scaffold tower states its rated capacity and maximum
damaged boards; the next test due date is derived from the last
recorded test. A failed outcome, a load test below rated
capacity, damaged boards above the stated ceiling, a failed
guardrail or a failed castor brake takes the tower out of
service until a later passing test returns it. A failed tag
alone keeps it in use but is reported. The report totals the
rated capacity actually in use.

```bash
casebridge scaffold-tower-add --code SCAF-1 --rated-capacity-kg 600
casebridge scaffold-tower-test 1 --tested-by-staff-id 1 \
  --outcome pass --load-test-kg 600
casebridge report-scaffold-towers
```

## Welding sets

Each welding set states its rated current, minimum insulation
resistance and maximum damaged cables; the next test due date is
derived from the last recorded test. A failed outcome,
insulation below the stated minimum, damaged cables above the
stated ceiling, a failed earth clamp or a failed thermal cutout
takes the set out of service until a later passing test returns
it. A failed display alone keeps it in use but is reported. The
report totals the rated current actually in use.

```bash
casebridge welding-set-add --code WELD-1 --rated-current-a 200
casebridge welding-set-test 1 --tested-by-staff-id 1 \
  --outcome advisory --damaged-cables 2 \
  --defects-detail "cable sheath cut"
casebridge report-welding-sets
```
