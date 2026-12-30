# UPS units, intruder alarms, aircon units and automatic doors

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## UPS units

Each unit states a runtime target and a discharge-test interval;
the next test due date is derived from the last recorded test. A
failed outcome, battery health below the 70% floor or measured
runtime below the stated target makes the unit not ready until a
later passing test returns it. A pass requires health at or above
the floor and runtime at or above the target, and a failed test
requires a defects record. The report totals the capacity of units
currently ready.

```bash
casebridge ups-add --code UPS-1 --runtime-target-min 30 --battery-health-floor-pct 70
casebridge ups-test 1 --tested-by-staff-id 1 --outcome fail \
  --battery-health-pct 40 --runtime-min 5 --defects-detail "cells swollen"
casebridge report-ups
```

## Intruder alarms

Panels state a zone count, signalling path and service interval
with derived due dates. A failed test, any failed zone, a failed
standby battery or failed signalling takes the panel out of service
until a later pass returns it; a pass requires every zone tested
with none failed. An advisory with zones left untested keeps the
panel running but is reported. The report totals zones on panels
currently in use.

```bash
casebridge intruder-alarm-add --code ALM-1 --zones 8
casebridge intruder-alarm-test 1 --tested-by-staff-id 1 --outcome pass \
  --zones-tested 8
casebridge report-intruder-alarms
```

## Air conditioning units

Services record supply and return temperatures; the cooling drop
derives from return minus supply. Each unit states its own cooling
drop floor at registration (`--cooling-drop-floor-c-x10`, tenths of a
degree; no floor is assumed). A drop below the stated floor
marks the unit poor-cooling, and a failed outcome or a blocked
condensate takes it out of service until a later passing service
returns it. A pass requires the drop at or above the floor with the
condensate drain clear. The report totals cooling capacity in use.

```bash
casebridge aircon-add --code AC-1 --cooling-kw-x10 70 \
  --cooling-drop-floor-c-x10 50
casebridge aircon-service 1 --serviced-by-staff-id 1 --outcome advisory \
  --supply-temp-c-x10 220 --return-temp-c-x10 240 \
  --defects-detail "weak cooling"
casebridge report-aircon
```

## Automatic doors

Doors state a type and safety-check interval with derived due
dates, and their own closing-force ceiling at registration
(`--closing-force-ceiling-n`; no ceiling is assumed). A failed
check, a failed presence sensor or safety edge, or
a measured closing force above the stated ceiling takes the door out
of service until a later pass returns it; a pass requires sensors
and safety edge sound with force at or below the ceiling.

```bash
casebridge auto-door-add --code DOOR-1 --door-type swing \
  --closing-force-ceiling-n 150
casebridge auto-door-check 1 --checked-by-staff-id 1 --outcome pass \
  --closing-force-n 140
casebridge report-auto-doors
```
