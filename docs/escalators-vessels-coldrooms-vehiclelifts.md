# Escalators, pressure vessels, cold rooms and vehicle lifts

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Escalators

Each escalator states its capacity, maximum brake distance and
maximum missing comb teeth; the next test due date is derived
from the last recorded test. A failed outcome, a brake distance
above the stated ceiling, missing comb teeth above the stated
ceiling, a failed emergency stop or a failed skirt switch takes
the escalator out of service until a later passing test returns
it. A pass requires both measures within their ceilings and the
emergency stop, skirt switch and handrail all sound. A failed
handrail alone keeps it in use but is reported. The report totals
the capacity actually in use.

```bash
casebridge escalator-add --code ESC-1 --capacity-persons-h 5000
casebridge escalator-test 1 --tested-by-staff-id 1 \
  --outcome advisory --handrail-failed \
  --defects-detail "handrail worn"
casebridge report-escalators
```

## Pressure vessels

Each vessel states its volume, design pressure and maximum wall
loss; the next test due date is derived from the last recorded
test. A failed outcome, a test pressure below design pressure,
wall loss above the stated ceiling, a failed relief valve or a
failed drain valve takes the vessel out of service until a later
passing test returns it. An illegible nameplate alone keeps it in
use but is reported. The report totals the volume actually in
use.

```bash
casebridge pressure-vessel-add --code PV-1 --design-pressure-bar 16
casebridge pressure-vessel-test 1 --tested-by-staff-id 1 \
  --outcome pass --test-pressure-bar 16
casebridge report-pressure-vessels
```

## Cold rooms

Each cold room states its storage volume, maximum pull-down time
and maximum door seal gap; the next test due date is derived from
the last recorded test. A failed outcome, a pull-down slower than
the stated ceiling, a door seal gap above the stated ceiling, a
failed compressor or a failed temperature alarm takes the room
out of service until a later passing test returns it. A failed
light alone keeps it in use but is reported. The report totals
the storage volume actually in use.

```bash
casebridge cold-room-add --code CR-1 --storage-volume-m3 80
casebridge cold-room-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-cold-rooms
```

## Vehicle lifts

Each vehicle lift states its rated capacity and maximum arm
wear; the next test due date is derived from the last recorded
test. A failed outcome, a load test below rated capacity, arm
wear above the stated ceiling, a failed safety lock or a failed
cable takes the lift out of service until a later passing test
returns it. A damaged pad alone keeps it in use but is reported.
The report totals the rated capacity actually in use.

```bash
casebridge vehicle-lift-add --code VL-1 --rated-capacity-kg 3500
casebridge vehicle-lift-test 1 --tested-by-staff-id 1 \
  --outcome advisory --arm-wear-pct 18 \
  --defects-detail "arm wear high"
casebridge report-vehicle-lifts
```
