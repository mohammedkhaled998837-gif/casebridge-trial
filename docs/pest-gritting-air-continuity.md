# Pest control, gritting, air quality and continuity

Operations only; none of these registers record client matters or
legal advice. Contractor, treatment, location, area, room, findings
and action detail never appear in reports or CSV registers.

## Pest control

Each contract states a visit interval; the next visit due date is
derived from the last recorded visit. A visit finding high activity
requires a treatment record and puts the contract into treatment
until a later visit finds none or low activity. A contract with
unresolved high activity cannot be ended.

```bash
casebridge pest-contract-add --code PEST-1 --visit-interval-days 42
casebridge pest-visit 1 --visited-by-staff-id 1 --activity-found high \
  --treatment-detail "bait stations replaced"
casebridge report-pest
```

## Winter gritting

Salt stores state capacity and a minimum level; stock can never go
negative or over capacity. A gritting run records the forecast
minimum temperature (tenths of a degree) and salt used, deducting
stock in the same transaction; a run the store cannot cover is
refused. Whether gritting is expected is judged against the
clinic's own stated threshold (`--gritting-threshold-c-x10`, tenths
of a degree); no threshold is assumed.

```bash
casebridge salt-store-add --code SALT-1 --stock-kg 200 --minimum-kg 100
casebridge gritting-run 1 --run-by-staff-id 1 --salt-used-kg 60 \
  --forecast-min-c-x10 -10 --gritting-threshold-c-x10 30
casebridge report-gritting
```

## Indoor air quality

CO2 readings are judged by derived band: good up to 800ppm, fair to
1000, poor to 1500, very poor above. Poor or very poor air requires
a recorded ventilation action. Calibration due dates derive from the
stated interval; calibrating returns a monitor to use.

```bash
casebridge air-monitor-add --code AIR-1 --last-calibrated-on 2026-01-01
casebridge air-reading 1 --recorded-by-staff-id 1 --co2-ppm 1400 \
  --ventilation-action "opened windows"
casebridge report-air
```

## Business continuity

Exercises record scenario, lead, participants, recovery minutes and
outcome; a failed exercise requires findings. Follow-up actions have
a named owner and due date, stay open until completed or dropped
with a reason, and are named overdue once past due. The report also
names scenarios never exercised.

```bash
casebridge continuity-exercise --reference BC-1 --led-by-staff-id 1 \
  --scenario power_loss --participants 8 --recovery-minutes 45
casebridge continuity-action-add 1 --owner-staff-id 1 \
  --action-detail "service generator" --due-on 2026-02-15
casebridge report-continuity
```
