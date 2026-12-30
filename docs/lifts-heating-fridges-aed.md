# Lifts, heating plant, kitchen fridges and defibrillators

Operations only; none of these registers record client matters or
legal advice. Location, defects, action and findings detail never
appear in reports or CSV registers.

## Passenger lifts

Each lift states a service interval; the next service due date is
derived from the last recorded service. A failed service requires a
defects record and isolates the lift until a later advisory or pass
returns it to use; a pass requires the alarm to have been tested.

```bash
casebridge lift-add --code LIFT-1 --service-interval-days 182
casebridge lift-service 1 --serviced-by-staff-id 1 --outcome fail \
  --defects-detail "door sensor fault"
casebridge report-lifts
```

## Heating plant

Boilers state a service interval with derived due dates. Checks
judge flow temperature and system pressure against stated bands:
safe, caution, or unsafe. An unsafe check requires an action record
and isolates the boiler until a later check is safe or caution.

```bash
casebridge boiler-add --code BOILER-1 --fuel gas
casebridge heating-check 1 --checked-by-staff-id 1 --flow-temp-c 70 \
  --pressure-bar-x10 15
casebridge report-heating
```

## Kitchen fridges and freezers

Each unit states its maximum temperature with
`--target-max-c-x10`; no kind default is assumed. A log above the maximum is warm and requires an
action record; two warm logs in a row quarantine the unit until a
log at or below the maximum returns it to use.

```bash
casebridge fridge-add --code FRIDGE-1 --target-max-c-x10 50
casebridge fridge-log 1 --recorded-by-staff-id 1 --temp-c-x10 80 \
  --action-detail "door seal checked"
casebridge report-fridges
```

## Defibrillators

Readiness is derived, never typed: pads and battery must be in date
and the latest check must have passed with pads present and the
cabinet accessible. Each unit states its own check interval at
registration (`--check-interval-days`; no interval is assumed) and
checks are due that many days after the last one; replacing pads or
battery records the new expiry and readiness is re-derived.

```bash
casebridge defibrillator-add --code AED-1 --pads-expire-on 2027-06-01 \
  --battery-expire-on 2028-01-01 --check-interval-days 30
casebridge defibrillator-check 1 --checked-by-staff-id 1 --self-test pass
casebridge report-defibrillators
```
