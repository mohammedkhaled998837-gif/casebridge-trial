# Mobility scooters, hearing loops, water softeners and heat pumps

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Mobility scooters

Each mobility scooter states its range, minimum battery range and
maximum tyre wear; the next test due date is derived from the
last recorded test. A failed outcome, battery range below the
stated minimum, tyre wear above the stated ceiling, a failed
brake or a failed steering takes the scooter out of service
until a later passing test returns it. A pass requires both
measures within their limits and the brake, steering and light
all sound. A failed light alone keeps it in use but is reported.
The report totals the range actually in use.

```bash
casebridge mobility-scooter-add --code SCOOTER-1 --range-km 36
casebridge mobility-scooter-test 1 --tested-by-staff-id 1 \
  --outcome advisory --light-failed \
  --defects-detail "rear light blank"
casebridge report-mobility-scooters
```

## Hearing loops

Each hearing loop states its seats covered, minimum field
strength and maximum background noise; the next test due date is
derived from the last recorded test. A failed outcome, field
strength below the stated minimum, background noise above the
stated ceiling, a failed amplifier or a failed loop cable takes
the loop out of service until a later passing test returns it. A
failed sign alone keeps it in use but is reported. The report
totals the seats actually covered.

```bash
casebridge hearing-loop-add --code LOOP-1 --seats-covered 60
casebridge hearing-loop-test 1 --tested-by-staff-id 1 --outcome pass
casebridge report-hearing-loops
```

## Water softeners

Each water softener states its flow rate, minimum salt level and
maximum output hardness; the next test due date is derived from
the last recorded test. A failed outcome, salt level below the
stated minimum, output hardness above the stated ceiling, a
failed resin tank or a failed control valve takes the softener
out of service until a later passing test returns it. A failed
display alone keeps it in use but is reported. The report totals
the flow actually in use.

```bash
casebridge water-softener-add --code SOFTENER-1 \
  --flow-litres-per-minute 40
casebridge water-softener-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-water-softeners
```

## Heat pumps

Each heat pump states its heating capacity, minimum coefficient
of performance (in tenths) and maximum refrigerant leak; the
next test due date is derived from the last recorded test. A
failed outcome, coefficient of performance below the stated
minimum, refrigerant leak above the stated ceiling, a failed
compressor or a failed fan takes the pump out of service until a
later passing test returns it. A failed display alone keeps it
in use but is reported. The report totals the heating capacity
actually in use.

```bash
casebridge heat-pump-add --code HEATPUMP-1
casebridge heat-pump-test 1 --tested-by-staff-id 1 \
  --outcome advisory --refrigerant-leak-grams 200 \
  --defects-detail "refrigerant leak at valve"
casebridge report-heat-pumps
```
