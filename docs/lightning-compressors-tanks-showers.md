# Lightning protection, air compressors, fuel tanks and emergency showers

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Lightning protection

Each system states a down-conductor count and an earth resistance
ceiling; the next inspection due date is derived from the last
recorded inspection. A failed outcome, any failed conductor,
broken continuity or earth resistance above the stated ceiling
takes the system out of service until a later passing inspection
returns it. A pass requires every conductor tested with none
failed, continuity and surge protection sound, and resistance at
or below the ceiling. A failed surge device alone keeps the system
in use but is reported as unprotected.

```bash
casebridge lightning-add --code LPS-1 --down-conductors 4
casebridge lightning-inspect 1 --inspected-by-staff-id 1 --outcome fail \
  --conductors-failed 1 --earth-resistance-ohms-x10 180 \
  --defects-detail "conductor severed"
casebridge report-lightning
```

## Air compressors

Units state a receiver size and a maximum pressure with derived
examination due dates. A failed outcome, a failed relief valve or
measured working pressure above the stated maximum takes the unit
out of service until a later pass returns it; a pass requires the
relief valve, gauge and drain sound and pressure at or below the
maximum. A faulty gauge or blocked drain is reported without
isolating the unit. The report totals receiver litres currently
in use.

```bash
casebridge compressor-add --code CMP-1 --max-pressure-bar-x10 100
casebridge compressor-examine 1 --examined-by-staff-id 1 --outcome pass
casebridge report-compressors
```

## Fuel tanks

Tanks state capacity, bund capacity and a reserve level. Bund
adequacy is derived from the 110 percent rule, never typed, and a
level at or below the stated reserve is reported as low fuel with
the stored litres derived from capacity. A failed outcome, a
detected leak or a contaminated bund takes the tank out of service
until a later passing inspection returns it; a pass requires no
leak, a clean bund and a sound gauge.

```bash
casebridge fuel-tank-add --code TANK-1 --capacity-litres 5000 \
  --bund-capacity-litres 5500
casebridge fuel-tank-inspect 1 --inspected-by-staff-id 1 \
  --outcome advisory --level-pct 15
casebridge report-fuel-tanks
```

## Emergency showers

Units state shower and eyewash flow floors with a short activation
check interval and derived due dates. A failed outcome, measured
flow below either stated floor or blocked access takes the unit
out of service until a later passing check returns it; a pass also
requires water temperature inside the tepid band. Temperature
outside the band alone is reported without isolating the unit.

```bash
casebridge emergency-shower-add --code SHW-1
casebridge emergency-shower-check 1 --checked-by-staff-id 1 --outcome pass
casebridge report-emergency-showers
```
