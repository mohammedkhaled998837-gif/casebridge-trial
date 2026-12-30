# Rainwater tanks, pressure washers, dehumidifiers and water coolers

Operations only; none of these registers record client matters or
legal advice. Location and defects detail never appear in reports
or CSV registers.

## Rainwater tanks

Each rainwater tank states its capacity, minimum stored level and
maximum filter blockage; the next test due date is derived from
the last recorded test. A failed outcome, stored level below the
stated minimum, filter blockage above the stated ceiling, a
failed pump or a failed overflow valve takes the tank out of
service until a later passing test returns it. A pass requires
both measures within their limits and the pump, overflow valve
and gauge all sound. A failed gauge alone keeps it in use but is
reported. The report totals the capacity actually in use.

```bash
casebridge rainwater-tank-add --code TANK-1 --capacity-litres 8000
casebridge rainwater-tank-test 1 --tested-by-staff-id 1 \
  --outcome advisory --gauge-failed \
  --defects-detail "gauge glass cracked"
casebridge report-rainwater-tanks
```

## Pressure washers

Each pressure washer states its flow rate, minimum outlet
pressure (in tenths of a bar) and maximum hose damage count; the
next test due date is derived from the last recorded test. A
failed outcome, outlet pressure below the stated minimum, hose
damage above the stated ceiling, a failed pump or a failed
trigger takes the washer out of service until a later passing
test returns it. A failed gauge alone keeps it in use but is
reported. The report totals the flow actually in use.

```bash
casebridge pressure-washer-add --code WASHER-1
casebridge pressure-washer-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-pressure-washers
```

## Dehumidifiers

Each dehumidifier states its extraction capacity, minimum
extraction rate and maximum tank level; the next test due date
is derived from the last recorded test. A failed outcome,
extraction rate below the stated minimum, tank level above the
stated ceiling, a failed compressor or a failed humidistat takes
the unit out of service until a later passing test returns it. A
failed display alone keeps it in use but is reported. The report
totals the extraction capacity actually in use.

```bash
casebridge dehumidifier-add --code DEHUM-1 \
  --extraction-litres-per-day 30
casebridge dehumidifier-test 1 --tested-by-staff-id 1 \
  --outcome pass
casebridge report-dehumidifiers
```

## Water coolers

Each water cooler states its flow capacity, minimum flow rate
and maximum outlet temperature; the next test due date is
derived from the last recorded test. A failed outcome, flow rate
below the stated minimum, outlet temperature above the stated
ceiling, a failed chiller or a failed pump takes the cooler out
of service until a later passing test returns it. A failed
display alone keeps it in use but is reported. The report totals
the flow capacity actually in use.

```bash
casebridge water-cooler-add --code COOLER-1
casebridge water-cooler-test 1 --tested-by-staff-id 1 \
  --outcome advisory --outlet-temp-c 20 \
  --defects-detail "outlet water warm"
casebridge report-water-coolers
```
