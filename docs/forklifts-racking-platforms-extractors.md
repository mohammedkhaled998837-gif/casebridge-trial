# Forklifts, pallet racking, access platforms and dust extractors

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Forklifts

Each forklift states its rated capacity and maximum chain wear;
the next thorough-examination due date is derived from the last
recorded test. A failed outcome, a load test below rated capacity,
chain wear above the stated ceiling, a failed brake or a failed
mast takes the forklift out of service until a later passing test
returns it. A pass requires the load test at or above rated
capacity, chain wear within the ceiling, and brake, mast and
beacon all sound. A failed beacon alone keeps it in use but is
reported. The report totals the rated capacity actually in use.

```bash
casebridge forklift-add --code FL-1 --rated-capacity-kg 2000
casebridge forklift-test 1 --tested-by-staff-id 1 \
  --outcome advisory --load-test-kg 2000 --beacon-failed \
  --defects-detail "beacon dark"
casebridge report-forklifts
```

## Pallet racking

Each bay states its pallet positions and maximum upright lean; the
next check due date is derived from the last recorded check. A
failed outcome, lean above the stated ceiling, missing beam clips
or a damaged upright takes the bay out of service until a later
passing check returns it. A failed load notice alone keeps it in
use but is reported, because loaders then have no stated limit.
The report totals the pallet positions actually in use.

```bash
casebridge pallet-racking-add --code RK-1 --pallet-positions 30
casebridge pallet-racking-check 1 --checked-by-staff-id 1 \
  --outcome pass
casebridge report-pallet-racking
```

## Access platforms

Each platform states its platform capacity and maximum height; the
next test due date is derived from the last recorded test. A
failed outcome, a load test below platform capacity, a failed tilt
alarm or failed emergency descent takes the platform out of
service until a later passing test returns it. A failed battery
alone keeps it in use but is reported. The report totals the
platform capacity actually in use.

```bash
casebridge access-platform-add --code AP-1
casebridge access-platform-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-access-platforms
```

## Dust extractors

Each extractor states its hood count and minimum capture velocity;
the next test due date is derived from the last recorded test. A
failed outcome, capture velocity below the stated floor, a failed
duct or a failed filter takes the extractor out of service until a
later passing test returns it. A failed gauge alone keeps it in
use but is reported, because the operator then has no continuous
warning. The report totals the hoods actually in use.

```bash
casebridge dust-extractor-add --code DE-1 --hood-count 6
casebridge dust-extractor-test 1 --tested-by-staff-id 1 \
  --outcome advisory --capture-velocity-cm-s 20 \
  --defects-detail "weak capture"
casebridge report-dust-extractors
```
