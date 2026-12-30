# Gas detectors, fire dampers, smoke vents and sewage pumps

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Fixed gas detectors

Each detector states a sensor count, gas type and alarm threshold;
the next calibration due date is derived from the last recorded
calibration. A failed outcome, any failed sensor, a failed alarm
or span error above ten percent takes the detector out of service
until a later passing calibration returns it. A pass requires
every sensor tested with none failed, the alarm sound, zero drift
within five percent and span error within ten percent. Zero drift
beyond five percent alone keeps the detector in use but is
reported, so drift is corrected before it becomes a span failure.

```bash
casebridge gas-detector-add --code GAS-1 --sensor-count 4
casebridge gas-detector-calibrate 1 --calibrated-by-staff-id 1 \
  --outcome advisory --zero-drift-pct 9 \
  --defects-detail "zero drifting up"
casebridge report-gas-detectors
```

## Fire dampers

Dampers state duct dimensions and a fusible-link rating; duct area
is derived from the dimensions and test due dates from the last
recorded drop test. A failed outcome, a damper that does not
release, blades closing below ninety-five percent or a found
obstruction takes it out of service until a later passing test
returns it. A pass also requires the damper reset after the test;
a damper left unreset is reported so the duct is not left shut.

```bash
casebridge fire-damper-add --code FD-1 --duct-width-mm 600 \
  --duct-height-mm 400
casebridge fire-damper-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-fire-dampers
```

## Smoke vents

Vents state a free area and a minimum opening angle with derived
test due dates. A failed outcome, a measured opening angle below
the stated floor, a found obstruction or a failed manual override
takes the vent out of service until a later passing test returns
it; a pass also requires the battery backup sound. A failed
battery alone keeps the vent in use but is reported. The report
totals the vent area currently in use.

```bash
casebridge smoke-vent-add --code AOV-1 --vent-area-m2-x100 150
casebridge smoke-vent-test 1 --tested-by-staff-id 1 --outcome pass \
  --opening-angle-deg 90
casebridge report-smoke-vents
```

## Sewage pumping stations

Stations state a pump count, chamber capacity and a high-level
threshold; stored litres are derived from the measured level. One
failed pump leaves the station running on its standby and is
reported as degraded, while every pump failed, a failed float
switch or a failed outcome takes it out of service until a later
passing check returns it. A pass requires every pump running, the
float switch and high-level alarm sound, and the level below the
high threshold. A high level or a failed alarm is reported
without isolating the station.

```bash
casebridge sewage-pump-add --code SP-1 --pump-count 2
casebridge sewage-pump-check 1 --checked-by-staff-id 1 \
  --outcome advisory --pumps-running 1 --pumps-failed 1 \
  --level-pct 85 --defects-detail "duty pump tripped"
casebridge report-sewage-pumps
```
