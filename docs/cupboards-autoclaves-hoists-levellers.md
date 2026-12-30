# Fume cupboards, autoclaves, hoists and dock levellers

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Fume cupboards

Each cupboard states its sash width and minimum face velocity; the
next containment-test due date is derived from the last recorded
test. A failed outcome, face velocity below the stated floor, a
failed sash alarm or failed smoke containment takes the cupboard
out of service until a later passing test returns it. A pass
requires velocity at or above the floor with sash alarm,
containment and flow monitor all sound. A failed flow
monitor alone keeps the cupboard in use but is reported, because
the operator then has no continuous warning. The report totals
the sash width actually in use.

```bash
casebridge fume-cupboard-add --code FC-1 --sash-width-mm 1500
casebridge fume-cupboard-test 1 --tested-by-staff-id 1 \
  --outcome advisory --flow-monitor-failed \
  --defects-detail "monitor dark"
casebridge report-fume-cupboards
```

## Autoclaves

Autoclaves state chamber size, minimum sterilising temperature
and minimum hold; test due dates derive from the last recorded
test. A failed outcome, peak temperature or hold below the stated
floors, a failed door seal or a failed biological indicator takes
the autoclave out of service until a later passing test returns
it. A pass requires temperature and hold at or above the floors
with pressure gauge, door seal and indicator sound. A failed
pressure gauge alone keeps it in use but is reported, because
temperature and hold were still proven. The report totals the
chamber litres actually in use.

```bash
casebridge autoclave-add --code AC-1 --chamber-litres 150
casebridge autoclave-test 1 --tested-by-staff-id 1 \
  --outcome advisory --peak-temp-c 130 --door-seal-failed \
  --defects-detail "seal perished"
casebridge report-autoclaves
```

## Hoists

Hoists state a safe working load; the next thorough-examination
due date derives from the last recorded load test. A failed
outcome, a load test below the safe working load, a failed brake
or failed emergency lowering takes the hoist out of service until
a later passing test returns it. A pass requires a load test at
or above the safe working load with brake, emergency lowering and
battery sound. A failed battery alone keeps it in use but is
reported, because it then depends on mains power alone. The
report totals the safe working load actually in use.

```bash
casebridge hoist-add --code H-1 --safe-working-load-kg 250
casebridge hoist-test 1 --tested-by-staff-id 1 \
  --outcome pass --load-test-pct-swl 125
casebridge report-hoists
```

## Dock levellers

Levellers state capacity, platform width and maximum platform
drift under load; check due dates derive from the last recorded
check. A failed outcome, drift above the stated ceiling, a failed
lip or failed hydraulics takes the leveller out of service until
a later passing check returns it. A pass requires drift at or
below the ceiling with lip, hydraulics and safety leg sound. A
failed safety leg alone keeps it in use but is reported, because
maintenance then has no prop. The report totals the capacity
actually in use.

```bash
casebridge dock-leveller-add --code DL-1 --capacity-kg 8000
casebridge dock-leveller-check 1 --checked-by-staff-id 1 \
  --outcome advisory --drift-mm 25 \
  --defects-detail "drifts under load"
casebridge report-dock-levellers
```
