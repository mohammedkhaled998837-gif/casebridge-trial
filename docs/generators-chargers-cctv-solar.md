# Generators, EV chargers, CCTV cameras and solar arrays

Operations only; none of these registers record client matters or
legal advice. Location, defects and findings detail never appear in
reports or CSV registers.

## Backup generators

Each generator states a load-test interval; the next test due date is
derived from the last recorded test. A failed outcome, a failed start
or fuel below the 25% reserve floor makes the set not ready until a
later passing test returns it. A pass requires the set to have
started with fuel at or above the reserve floor, and a failed test
requires a defects record.

```bash
casebridge generator-add --code GEN-1 --test-interval-days 30
casebridge generator-test 1 --tested-by-staff-id 1 --outcome fail \
  --start-failed --defects-detail "starter motor fault"
casebridge report-generators
```

## EV charge points

Chargers state a connector, rated power and inspection interval with
derived due dates. A failed inspection, a damaged cable or an
untested earth takes the charger out of service until a later pass
returns it; an advisory keeps it running but is reported. The report
totals the power currently available from in-use chargers.

```bash
casebridge ev-charger-add --code EV-1 --connector ccs --power-kw-x10 500
casebridge ev-charger-inspect 1 --inspected-by-staff-id 1 \
  --outcome advisory --defects-detail "worn holster"
casebridge report-ev-chargers
```

## CCTV cameras

Each camera states a retention target in days and a check interval.
A check that finds the camera not recording, or its image not clear,
requires a findings record and puts the camera at fault until a later
clean check. Observed retention below the stated target is reported
as short even while the camera keeps recording.

```bash
casebridge cctv-camera-add --code CAM-1 --retention-target-days 31
casebridge cctv-check 1 --checked-by-staff-id 1 \
  --retention-days-observed 12
casebridge report-cctv
```

## Rooftop solar arrays

Each reading states the generation expected for the day alongside the
generation measured; the verdict derives from the ratio. An inverter
fault, or generation below the clinic-stated fault ratio, requires a
findings record and puts the array at fault. Generation below the
clinic-stated underperforming ratio is underperforming. Arrays with no reading for over 35
days are reported as stale.

```bash
casebridge solar-array-add --code PV-1 --capacity-kwp-x10 250 --panels 60 --fault-ratio-pct 50 --underperforming-ratio-pct 80
casebridge solar-reading 1 --recorded-by-staff-id 1 \
  --generation-kwh-x10 700 --expected-kwh-x10 1000
casebridge report-solar
```
