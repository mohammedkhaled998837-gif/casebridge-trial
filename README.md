# Casebridge

Casebridge is a command-line administration tool for a legal-aid clinic:
intakes and screening, matters and deadlines, appointments and sessions,
volunteers, funding, governance, premises and equipment operations, and
the registers a clinic needs day to day — with CSV/JSON import/export,
structured logging, health/metrics reporting, and an audit trail. The
full domain catalogue is in `docs/domains.md`.

**Operations only.** Casebridge records and coordinates clinic work. It does
not provide legal advice, assess the merits of any case, or determine
anyone's eligibility for representation. Screening bands and checklists are
administrative prompts that a clinic must configure to its own published
criteria and professional obligations.

## Install

```bash
python -m pip install .
casebridge --version
```

## Requirements

- Python 3.10 or newer. One runtime dependency (`structlog`) for
  structured JSON logging; storage is SQLite.
- For development: the locked set in `requirements-dev.txt`
  (pytest, pytest-cov, ruff, mypy, pip-audit, build), mirrored in
  `uv.lock`.

## Quick start

The quick start uses its own separate `quickstart.db`, so its ids
(person 1, intake 1) never collide with the workday example's
`clinic.db` below; delete `quickstart.db` to run it again from scratch.

```bash
python -m pip install -e .
casebridge --db quickstart.db --actor "Ana Ruiz" init
casebridge --db quickstart.db --actor "Ana Ruiz" staff-add --name "Ana Ruiz" --role attorney --languages en,es --capacity 20
casebridge --db quickstart.db --actor "Ana Ruiz" person-add --name "Sam Lee" --language en --household-size 3 --monthly-income-cents 2100
casebridge --db quickstart.db --actor "Ana Ruiz" intake-add --person-id 1 --issue housing --summary "Eviction notice received" --received-on 2026-01-05 --adverse "Harbor Properties"
cat > clinic-choices.json <<'JSON'
{"eligibility_base_cents": 180000, "eligibility_per_person_cents": 65000, "eligibility_borderline_percent": 125, "staff_capacity": 20, "receipt_threshold_cents": 2500, "supervisor_threshold_cents": 50000, "small_cell_threshold": 5, "attention_within_days": 14}
JSON
casebridge --db quickstart.db --actor "Ana Ruiz" intake-screen 1 --screener-id 1 --choices-file clinic-choices.json
casebridge --db quickstart.db --actor "Ana Ruiz" intake-accept 1 --title "Lee housing matter" --opened-on 2026-01-06 --lead-staff-id 1
casebridge --db quickstart.db --json report-summary
```

Money entry, screen, commands and CSV import alike: a plain number
is whole units — plain `75` = `75.00`, stored as 7500 minor units in a
two-place currency, and `2100` above is stored as 210000. The multiplier
is your currency's ISO 4217 minor unit: pass `--currency JPY` and plain
`75` is stored as 75 (yen has no minor unit); `--currency KWD` stores
`75.500` as 75500 fils. The same `--currency` governs `csv-import` and
`csv-export`, so an export re-imports exactly. The database saves one
clinic currency: the first `--currency` (or `clinic_currency` in the
choices file, saved from the screen) records it, later commands read
money in it without repeating the flag, and changing it while amounts
exist is refused. Grant commands are the exception: their amounts are
read in the grant's own saved currency, and a `--currency` that differs
from the grant's is refused.

The numbers in `clinic-choices.json` above are one example clinic's
published choices; replace every number with your own clinic's policy —
the program invents none of them and refuses a missing file or number.

Screening states: `within`/`borderline`/`over` is the income band from
your choices. Conflict `clear` means no match; `warning` (a former
client, exact or near-name spelling) is recorded for a human to judge
and does not block acceptance; `hit` moves the intake to
`conflict_pending`, where it waits in the attention report until a
supervisor overrides with a recorded reason. An opponent who is a
pending applicant (or the applicant named adverse on another pending
intake) is likewise a hit for a supervisor, not a silent pass. An
opponent learned later — even after acceptance, on an open matter —
is added with `intake-adverse-add` (or the screen form), which
records it and rechecks conflict at once, alerting a supervisor in
the attention report on a hit; correcting a person with `person-update`
after screening invalidates that screening, so it must be redone.

Every change requires `--actor`; the actor must be an active staff member
(by name or `staff:<id>`) and is recorded in the audit log (`audit-list`).
Before the first staff member exists, that person's own name creates them.
Add `--json` before the command for machine-readable output.

## A full workday, step by step

This is an ordinary operating day at a legal-aid clinic, from start to
finish, using the ready-made files in `examples/workday/`. The files
carry natural errors like the ones in everyday spreadsheets: a
duplicate row, a missing cell, and a date written another way. The
point is to see the program report every error by line number and
import the good rows exactly once, without making duplicates.

Casebridge is an operations and record-keeping tool only; it does not
provide legal advice or decide anyone's eligibility for representation.

### 1. Start of day: database and team

Run every command from the project folder itself (the one containing
`examples/`), and copy the choices file first:
`cp examples/workday/clinic-choices.json .`

```bash
casebridge --db clinic.db --actor "Ana Ruiz" init
casebridge --db clinic.db --actor "Ana Ruiz" csv-import staff examples/workday/staff.csv
```

Expected: the database is created, then `imported=2` for the two team
members. Each member's capacity is written in the file itself (Ana 20,
Omar 15) because it is the clinic's choice; the program invents no
default capacity, and an empty cell is refused by name.

Before screening, copy `examples/workday/clinic-choices.json` as
`clinic-choices.json` and change every number to your clinic's own
published policy: base income limit, per-person addition, borderline
percent, capacity, and the receipt, supervisor-approval, small-cell
and attention-window limits. The example numbers are one sample
clinic's, for trying the program only — not any country's rule — and
the program fills in no missing number.

### 2. People from a file with a duplicate and a missing cell

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import persons examples/workday/persons.csv
```

Expected: `imported=2`, `failed=2`, exit code `1`. That code means
"part entered, part refused", not that the whole day failed:

- The duplicate Sam Lee row is refused with `duplicate row` instead of
  creating a second person.
- The Mona Ali row is refused because the `household_size` cell is
  empty, and the message names the missing cell.

If the file came from Arabic Windows Excel and is refused as not
UTF-8, re-import choosing the encoding yourself: add
`--encoding windows-1256` to the end of the command. The program does
not guess the encoding or silently erase Arabic letters. Importing
the exact same file again is refused by its `file_id` instead of
duplicating people, and if every row is wrong it says plainly that
the file was not applied.

Copy the file as `persons-fixed.csv`, fill in Mona Ali's household
size from her real details (the sample value is `2`), and re-import:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import persons persons-fixed.csv
```

Expected: `imported=1`, `failed=3`. The only new person is Mona Ali;
people already recorded appear as duplicates and get no second
record, even when they have no contact details recorded.

### 3. Today's intakes: a differently written date and a duplicate

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import intakes examples/workday/intakes.csv
```

Expected: `imported=1`, `failed=2`, exit code `1`:

- The date `05/01/2026` is refused because day/month order in that
  shape differs by country and the program does not guess. The
  message shows the required shape with an example: `2026-01-05`.
- The duplicate benefits intake enters once; the second row shows as
  a duplicate.

Once you have confirmed the intended date yourself, copy the file as
`intakes-fixed.csv`, write the date as `YYYY-MM-DD` (in the sample:
`2026-01-05`), and re-import:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" csv-import intakes intakes-fixed.csv
casebridge --db clinic.db intake-list
```

Expected: `imported=1`, `failed=2`; the only new intake is the
housing one, and the intake list holds exactly two intakes.

### 4. Screening, accepting an intake, opening a matter

```bash
casebridge --db clinic.db --actor "Ana Ruiz" intake-screen 2 --screener-id 1 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" intake-accept 2 --title "Lee housing matter" --opened-on 2026-01-06 --lead-staff-id 1
```

Hand check before running: Sam Lee's household is 3 and the sample
limit is 180000 + 65000 x (3 - 1) = 310000 against income 210000, so
the expected band is `within` with `limit_cents=310000`.

Expected: screening shows the income band and the conflict state, and
acceptance opens a matter with `status=open` plus a document
checklist for that issue area. Screening is an administrative step
the clinic runs to its own published criteria; it is not a legal
decision.

### 5. Matter work: deadline, document, appointment

```bash
casebridge --db clinic.db --actor "Ana Ruiz" deadline-add --matter-id 1 --title "Reply to eviction notice" --kind filing --due-on 2026-01-20 --owner-id 1
casebridge --db clinic.db --actor "Ana Ruiz" document-receive 1 --received-on 2026-01-06
casebridge --db clinic.db --actor "Ana Ruiz" document-verify 1 --verified-by 1
casebridge --db clinic.db --actor "Ana Ruiz" appointment-book --person-id 1 --staff-id 1 --matter-id 1 --starts-at 2026-01-07T10:00:00+02:00 --ends-at 2026-01-07T11:00:00+02:00 --purpose "Housing advice session" --max-appointment-hours 4
```

The same matter needs a court filing fee paid today. Plain `75` is
75.00 whole units, stored as 7500 minor units; the second team member
approves it (never the requester), then it is paid:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" disbursement-request --matter-id 1 --description "Court filing fee" --amount-cents 75 --requested-by-staff-id 1 --category court_fee --incurred-on 2026-01-06
casebridge --db clinic.db --actor "Omar Adel" disbursement-decide 1 --decision approved --decided-by-staff-id 2 --on 2026-01-06 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" disbursement-pay 1 --on 2026-01-06
casebridge --db clinic.db --actor "Ana Ruiz" report-disbursements --as-of 2026-01-06
```

Expected: `amount_cents=7500`, then `status=paid`, and the report
shows `disbursements=1`, `committed_cents=7500`, `paid_cents=7500`
and `outstanding_cents=7500` (paid out, nothing recovered yet).

Appointment times must carry your clinic's offset from UTC. The sample
uses `+02:00`; use your own clinic's offset. If you forget it, the
error message shows a complete example of the shape instead of a
vague refusal.

### 6. End of day: reports, export, backup, restore

```bash
casebridge --db clinic.db report-summary --today 2026-01-06
casebridge --db clinic.db report-attention --as-of 2026-01-06 --choices-file clinic-choices.json
casebridge --db clinic.db --actor "Ana Ruiz" csv-export persons persons-out.csv
casebridge --db clinic.db --actor "Ana Ruiz" export backup.json
casebridge --db restored.db --actor "Ana Ruiz" init
casebridge --db restored.db --actor "Ana Ruiz" import backup.json
casebridge --db restored.db matter-list
casebridge --db clinic.db health
```

Expected: the day summary shows the open matter, the attention report
shows what needs follow-up, the persons export has `rows=3` with no
duplicates, the backup restores into a new database showing the same
matter, and health reports `status=ok`. Text output shows only
non-zero counts so the important numbers are not lost among hundreds
of zeros; add `--json` before the command if you need every count,
zeros included.

### The day's totals, worked by hand and compared

Work these out before running: team 2, people 3 (Sam and Youssef,
then Mona after the fix), intakes 2, adverse parties 1, matters 1,
deadlines 1, appointments 1, documents 4 (one verified, three still
required), disbursements 1. Those entities sum to
2+3+2+1+1+1+1+4+1 = 16. The backup
also carries one `applied_import_files` marker per file imported
during the day (staff, persons, corrected persons, intakes,
corrected intakes = 5), so the backup total is 16 + 5 = 21. Compare
with the `export` counts, the `import` output (`total_rows=21`), and
`report-summary` and `health`; any difference means stop the day and
investigate, not accept the number as-is.

### File and date formats and their sources

- CSV files follow [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180),
  the common comma-separated-values format. A semicolon file is read
  when the clinic chooses that delimiter, or refused with a message
  naming the separator problem.
- JSON import/export and structured logs follow
  [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259).
- Dates and times follow ISO 8601: dates as `YYYY-MM-DD`, times with
  a UTC offset such as `2026-01-07T10:00:00+02:00`:
  https://help.iso.org/en/articles/376284-iso-8601-international-standard-for-date-and-time-format
  Timestamps with offsets follow the
  [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339) profile.
- Language tags (for example `en`, `es`, `ar-EG`) follow BCP 47,
  [RFC 5646](https://www.rfc-editor.org/rfc/rfc5646).
- Text files are UTF-8 ([RFC 3629](https://www.rfc-editor.org/rfc/rfc3629))
  unless the user explicitly chooses another encoding such as
  windows-1256 for an Arabic Excel export; the program never guesses.
- No country rule, price, or legal deadline is invented in this
  example; any country- or authority-specific rule must come from its
  official source and be set as a named clinic setting, or chosen by
  the user.

## Usage

The full command reference is in `docs/commands.md`. A typical day:

```bash
# Who is waiting, ranked by explainable triage score?
casebridge --db clinic.db --json waitlist-list --queue housing --aging-points-per-day 2 --aging-cap-days 90 --eligibility-within-points 10 --eligibility-borderline-points 0 --eligibility-over-points -20 --eligibility-unassessed-points 0 --urgency-low-points 10 --urgency-normal-points 30 --urgency-high-points 60 --urgency-emergency-points 100
# Offer the next place and expire lapsed offers.
casebridge --db clinic.db --actor "Ana Ruiz" waitlist-offer-next --offered-on 2026-01-10 --valid-days 7 --aging-points-per-day 2 --aging-cap-days 90 --eligibility-within-points 10 --eligibility-borderline-points 0 --eligibility-over-points -20 --eligibility-unassessed-points 0 --urgency-low-points 10 --urgency-normal-points 30 --urgency-high-points 60 --urgency-emergency-points 100
casebridge --db clinic.db --actor "Ana Ruiz" waitlist-expire-offers --as-of 2026-01-18
# Recurring monthly check on a matter; resolving it chains the next.
casebridge --db clinic.db --actor "Ana Ruiz" deadline-rule-add --matter-id 1 \
  --title "Monthly status check" --kind follow_up --interval-days 30 --anchor-on 2026-01-15
casebridge --db clinic.db --actor "Ana Ruiz" deadline-generate --until 2026-04-01
# Bulk-onboard persons from a partner clinic spreadsheet.
casebridge --db clinic.db --actor "Ana Ruiz" --json csv-import persons persons.csv
```

## Workflow

1. **Intake** — record the person, issue area, urgency, and adverse parties.
2. **Screening** — `intake-screen` bands household income against the
   configured thresholds (`within`/`borderline`/`over`) and checks
   conflict both ways: an adverse party who is already a client, and an
   applicant named as an adverse party on an accepted intake. Conflict
   `clear` means no match; `warning` (a former client, exact or
   near-name spelling) is recorded for a human to judge and does not
   block acceptance; `hit` moves the intake to `conflict_pending`,
   where it waits in the attention report until a supervisor overrides
   with a recorded reason. An opponent who is a pending applicant (or
   the applicant named adverse on another pending intake) is likewise a
   hit for a supervisor, not a silent pass. An opponent learned later —
   even after acceptance, on an open matter — is added with
   `intake-adverse-add` (or the screen form), which records it and
   rechecks conflict at once, alerting a supervisor in the attention
   report on a hit; correcting a person with `person-update` after
   screening invalidates that screening, so it must be redone. Name
   matching folds case, accents, and punctuation.
3. **Acceptance** — a conflict hit or an over-band income blocks acceptance
   unless a named supervisor records an override reason. Acceptance opens
   a matter with an issue-area document checklist.
4. **Matter work** — assign a lead (capacity-checked), track deadlines and
   documents, book appointments, and refer out when the clinic cannot help.
5. **Closure** — pending deadlines or unverified required documents block
   closure unless a force reason is recorded.

When capacity is full, screened intakes wait on the triage queue
(`waitlist-add`): urgency points plus the clinic's own aging points per day waited, so
nobody is starved by newer emergencies. Offers expire and return to
waiting with aging credit intact. See `docs/waitlist-and-deadlines.md`.

## Domain catalogue

Every operational area — sessions, volunteers, funding, safeguarding,
governance, premises, equipment readiness and the rest — is catalogued
in `docs/domains.md`, with a guide per area under `docs/`.

## Appointments and interpreters

Booking refuses overlaps for the staff member, the client, and the
interpreter. If the client's language is not spoken by the staff member, an
interpreter covering that language and the appointment mode
(`in_person`, `phone`, `video`) is required.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Answered / succeeded |
| 1 | Negative answer: a domain rule refused the operation, or the record does not exist |
| 2 | Unusable input or environment: malformed values, unknown fields, missing actor |

Errors carry a stable code (`validation_error`, `not_found`,
`rule_violation`, `conflict`, `invalid_state`) in both text and JSON modes.

## Reports

`report-summary`, `report-caseload`, `report-deadlines`,
`report-funnel`, `report-interpreters`, `report-referrals`,
`report-waitlist`, `report-volunteers`, `report-funding`,
`report-feedback`, and `report-retention` aggregate live data
with SQL. Dates can be pinned
with `--today`/`--as-of` for reproducible reports.

## Health, metrics, and logging

```bash
casebridge --db clinic.db --country "United Kingdom" --json health     # integrity, schema, counts
casebridge --db clinic.db --country "United Kingdom" metrics           # Prometheus text format
casebridge --db clinic.db --log-level INFO --json report-summary
```

Logs are structlog JSON lines on stderr (command, outcome, duration;
never client data). `CASEBRIDGE_LOG_LEVEL` sets the default level.
Optional Sentry error tracking activates only when
`CASEBRIDGE_SENTRY_DSN` is set and the `sentry` extra is installed;
domain refusals and client data are never sent. See `.env.example`
and `docs/operations.md`.

## Import and export

`export` writes the whole database as JSON (owner-only file permissions).
`import` validates every field, rejects unknown fields and duplicate ids,
and applies the bundle in one transaction into an empty database only.
Schema v1-v20 bundles import with newer tables defaulted empty.

`csv-import persons|staff|intakes` imports spreadsheets with per-row
savepoints: good rows commit, bad rows are reported by line number,
and a partial import exits 1. `csv-export` writes the same entities
back out (`0600`).

## Environment

| Variable | Meaning |
|---|---|
| `CASEBRIDGE_LOG_LEVEL` | Structured log level (`DEBUG`/`INFO`/`WARNING`/`ERROR`) |
| `CASEBRIDGE_COUNTRY` | Optional sourced settings. Blank or unknown omits national checks. `--country` overrides it. |
| `CASEBRIDGE_SENTRY_DSN` | Optional Sentry DSN (needs `casebridge[sentry]`); unset disables error tracking |

## Architecture

Layered service design over one SQLite file: pure validation, a
single transaction boundary, domain modules (intakes, waitlist, matters,
checklists, recurrence, scheduling, sessions, partners, reports,
transfer, CSV import),
observability (structlog logging, health, Prometheus metrics), and a
thin CLI with no domain rules. Details in `docs/architecture.md`.

## Corrections and refunded gifts

See [Reading a closed month](docs/period-reports.md) for worked figures,
report dates and what can be recovered from older files.

Use `grant-expense-correct ID --reason REASON` or
`petty-transaction-correct ID --reason REASON`, with what is wrong:
`--amount-cents` (the new full amount), `--category` or `--description`.
The replacement links to the previous row and keeps its purchase date.
Its posting and the reversal both take effect today, on their budget
lines too. Reusing the original ID follows the chain.

If you void an entry and type it again with an earlier purchase date,
the same words link by themselves on the day of the void. Otherwise the
program asks: add `--replaces ID` if it is the same purchase, or
`--separate` if it is another one. The grant cost form on the screen has
the same two fields.

A refund removes a gift from a draft. For a submitted or paid claim,
check `report-gift-aid` for the claim reference and repayment due.
Record each amount given back, or taken off the claim before it was
paid, with
`gift-aid-claim-return ID --amount-cents AMOUNT [--on YYYY-MM-DD]`.
If the tax authority pays the claim in full all the same, record the
full payment. The amount to give back stays on the claim.
The morning list keeps the balance visible until it reaches zero.

For staff travel, `--rate-cents-per-km` takes integer minor units
per kilometre. Enter 45 for 0.45 in a two-place currency. Other
costs follow the ordinary whole-unit money convention.

## Deploy

A non-root container image with a healthcheck is provided:

Health checks work with no country selected. The morning list and
premises reports identify the checks they skipped under `omitted_limits`.
Use `--country "United Kingdom"` only where its [sourced settings](docs/sources-and-settings.md)
apply. The clinic currency is independent of that choice.

```bash
docker compose build
docker compose run --rm casebridge --actor "Ana Ruiz" report-summary
```

The database persists on the `casebridge-data` volume. Releases are
built by `.github/workflows/release.yml` on version tags; CI
(`.github/workflows/ci.yml`) runs tests with a coverage gate, lint,
format, typecheck, an anti-duplication cap, `pip-audit`, and a wheel smoke test across Linux,
Windows, and macOS on Python 3.10–3.13.

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps -e .
python -m pytest --cov=casebridge --cov-fail-under=91
ruff check src tests
ruff format --check src tests
mypy
python scripts/check_duplication.py --max-percent 23.6
pip-audit -r requirements-dev.txt
```

## Contributing

See `CONTRIBUTING.md` for conventions and checks, `docs/operations.md`
for the runbook, and `SECURITY.md` for the data handling model.

### Local screen

The same clinic day from the browser, on your own machine only:

```bash
casebridge --db clinic.db screen --choices-file clinic-choices.json
```

Open `http://127.0.0.1:8765` — team setup, import with preview before
applying, screening and acceptance, deadlines, documents and
appointments, payment, backup and restore. The screen uses the same
code as the commands, refuses any submission from an outside origin,
and every form carries a protection token.


## Not connected to the clinic workday

The README clinic day above exercises the intake/matter/report path. Every other existing module is listed here one by one, connected through its own commands outside that day; nothing is deleted. Measured 2026-12-29: loaded by a day command 306 of 314 modules; exercised by the day 153 (core 33 + attention scan 120), unexercised 161. Loaded is not exercised.

`absence`, `access_adjustments`, `access_equipment`, `access_platforms`, `accreditation_ops`, `accreditation`, `air_compressors`, `air_quality`, `aircon_units`, `annual_pack`, `annual_report`, `appraisals_report`, `appraisals`, `archive_boxes`, `asbestos`, `asset_audits`, `assets`, `attention_a`, `attention_b`, `attention_c`, `attention_common`, `attention_d`, `attention_registry`, `autoclaves`, `automatic_doors`, `backups`, `car_park_barriers`, `cctv_cameras`, `cleaning`, `cli_handlers_equipment`, `cli_parser_equipment`, `client_transport`, `cold_rooms`, `commands_air_continuity`, `commands_asbestos_coshh`, `commands_assets`, `commands_complaints`, `commands_education`, `commands_equality_access`, `commands_finance_ops`, `commands_fire_cleaning`, `commands_gov`, `commands_governance`, `commands_interpreters_transport`, `commands_pat_reminders`, `commands_people`, `commands_plan`, `commands_policies`, `commands_rooms_travel`, `commands_rota_safety`, `commands_training`, `commands_translation_archive`, `commands_visitors_utilities`, `command_registry`, `commands_water_access`, `commercial_dishwashers`, `commercial_ovens`, `complaints`, `confidential_waste`, `continuity`, `conveyor_belts`, `correspondence`, `coshh`, `cpd`, `csv_register`, `data_breaches`, `data_protection`, `defibrillators`, `dehumidifiers`, `digital`, `disbursements`, `dock_levellers`, `donations_pledges`, `donations`, `dse`, `dust_extractors`, `education_registrations`, `education`, `emergency_lighting`, `emergency_showers`, `equality`, `equipment_common`, `equipment_engine`, `equipment_hooks`, `equipment_lifecycle`, `equipment_specs_lifts_boilers`, `equipment_specs_generators_ev_chargers`, `equipment_specs_ups_intruder_alarms`, `equipment_specs_lightning_compressors`, `equipment_specs_gas_detectors_fire_dampers`, `equipment_specs_fume_cupboards_autoclaves`, `equipment_specs_forklifts_racking`, `equipment_specs_cranes_conveyors`, `equipment_specs_escalators_pressure_vessels`, `equipment_specs_sprinklers_pool_plant`, `equipment_specs_extinguishers_water_heaters`, `equipment_specs_fire_doors_barriers`, `equipment_specs_ovens_ice_machines`, `equipment_specs_scooters_hearing_loops`, `equipment_specs_rainwater_pressure_washers`, `equipment_registry`, `equipment_signatures`, `equipment_spec_parse`, `equipment_spec`, `equipment_specs`, `errortracking`, `escalators`, `ev_chargers`, `expense_claims`, `extraction_hoods`, `feedback`, `fire_dampers`, `fire_doors`, `fire_extinguishers`, `fire_safety`, `fire_sprinklers`, `first_aid`, `forklifts`, `fuel_tanks`, `fume_cupboards`, `funder_figures`, `funder_packs`, `funding_report`, `funding`, `gas_detectors`, `generators`, `gift_aid`, `governance_decisions`, `governance`, `grant_budgets`, `grant_milestones`, `grant_payments`, `gritting`, `hearing_loops`, `heat_pumps`, `heating`, `helpdesk`, `helpers_tables`, `hoists`, `ice_machines`, `impact`, `insurance`, `interpreter_bookings`, `interpreter_qa`, `intruder_alarms`, `involvement_actions`, `involvement`, `it_access`, `it_reviews`, `journey_report`, `journey`, `kitchen_fridges`, `language_access`, `language_materials`, `laundry_dryers`, `library`, `lifts`, `lightning_protection`, `limitation`, `listing_declared`, `lone_working`, `lost_property`, `makers`, `matters_records`, `mobility_scooters`, `observability_common`, `observability_counts_a`, `observability_counts_b`, `observability_counts_c`, `observability_gauges`, `observability_logging`, `observability_metrics`, `observability_tables`, `onboarding_report`, `onboarding`, `original_documents`, `outreach_reports`, `outreach`, `overhead_cranes`, `pallet_racking`, `parking`, `partnerships`, `pat_testing`, `pathways_report`, `pathways`, `pest_control`, `petty_cash`, `policies`, `pool_plants`, `post_room`, `ppe`, `premises`, `pressure_vessels`, `pressure_washers`, `probono`, `procurement_orders`, `procurement`, `programmes`, `prologues`, `qa`, `rainwater_tanks`, `records_log`, `records_schedule`, `recruitment_checks`, `recruitment`, `recurrence`, `reminders`, `retention_reports`, `retention`, `risks`, `roller_shutters`, `rooms_report`, `rooms`, `rota_swaps`, `rota`, `row_writes`, `safeguarding`, `safety`, `scaffold_towers`, `schema_early`, `schema_gov`, `schema_late`, `schema_people`, `schema_plan`, `schema_v10_equality`, `schema_v11_education`, `schema_v12_probono`, `schema_v13_policies`, `schema_v14_cpd`, `schema_v9_involvement`, `schema`, `session_rules`, `session_views`, `sewage_pumps`, `site_keys`, `smoke_vents`, `solar_arrays`, `stairlifts`, `strategy`, `supervision`, `supplies`, `table_registry`, `table_spec`, `tables_v15_donations`, `tables_v16_rota`, `tables_v17_rooms`, `tables_v18_petty`, `tables_v19_transport`, `tables_v20_translation`, `tables_v21_visitors`, `tables_v22_fire`, `tables_v23_pat`, `tables_v24_water`, `tables_v25_asbestos`, `tables_v26_pest`, `tail_lifts`, `timesheets`, `training_bookings`, `transfer_common`, `transfer_tables_gov`, `transfer_tables_people`, `transfer_tables_plan`, `transfer_tables`, `translation_jobs`, `travel`, `ups_units`, `utilities`, `vehicle_lifts`, `vehicle_pool`, `vehicle_reports`, `visitor_log`, `volunteer_reports`, `volunteer_training`, `volunteers`, `waste_compactors`, `water_coolers`, `water_heaters`, `water_safety`, `water_softeners`, `welding_sets`, `wellbeing`, `window_cradles`.

## API

Casebridge is a CLI, not a network service. Its machine-readable API
is `--json` output plus stable error codes and the 0/1/2 exit-code
contract, documented in `docs/commands.md`.

## Licence and authorship

Casebridge is MIT-licensed; see `LICENSE`. The copyright holder is
Trial Author, whose GitHub username is `trial-owner` — the
same person. Recent commits use that username as the author display
name; earlier commits keep the full name. History is not rewritten.

Runtime dependency licences, verified from the packages' PyPI
metadata (`License-Expression`) at the versions pinned in `uv.lock`:
`structlog` 26.1.0 is MIT OR Apache-2.0, and the optional
`sentry-sdk` 3.1.0 is MIT. `repometer.toml` records the same in
`licences.known` for licence scanners without an installed
environment.
