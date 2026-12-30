# Sources and settings — where every rule comes from

Page-one gate 2: each rule, rate, limit and file format names its
source with a link; a rule that belongs to one country is a setting
with the name of that country; what has no source is chosen by the
user, never made up. This page is that inventory for Casebridge,
checked 2026-12-29. Casebridge records clinic operations only; it
gives no legal advice and decides nobody's entitlement. A sourced
limit below is an operational setting, not a legal assessment.

## File formats (sourced)

| Format | Where used | Source |
|---|---|---|
| ISO 8601 date `YYYY-MM-DD` (e.g. `2026-01-05`) | every date cell and field; `05/01/2026` is refused, never guessed day-first vs month-first | [ISO 8601 notation](https://science.data.nasa.gov/fits/documentation/iso-time) |
| RFC 3339 timestamp with UTC offset | appointment and audit times; the offset is mandatory | [RFC 3339](https://datatracker.ietf.org/doc/html/rfc3339.html) |
| CSV: header row, comma fields, quoted fields may hold commas and newlines, CRLF line endings | `csv-import` / `csv-export` files from spreadsheets | [RFC 4180](https://ftp.nic.ad.jp/rfc/inline-errata/rfc4180.html) |
| BCP 47 language tag (`ar`, `en`, `ar-EG`) | person/staff language fields | [RFC 5646 (BCP 47)](https://rfc.akl.run/rfc5646) |
| SQLite database file | the clinic database (`--db`) | the file format of the SQLite program itself, via Python's `sqlite3` |
| JSON bundle | transfer/export bundle | the JSON text format every browser and spreadsheet tool reads |

List-valued CSV cells use `;` between values (e.g. `ar;en`) so CSV
quoting stays simple; that separator is this program's own documented
choice, shown in the README workday, not an external standard.

## Named country settings (sourced, one country only)

Implemented in `src/casebridge/settings.py` as `UNITED_KINGDOM`.
These numbers must not be reused for another country; another
country is added with its own verified source.

| Setting | Value | Source |
|---|---|---|
| Daily rest between working days | 11 hours | [GOV.UK rest breaks](https://www.gov.uk/rest-breaks-work/print) |
| Hot water stored / at outlets; cold water | stored at least 60°C; 50°C at outlets within a minute; cold below 20°C | [HSE hot and cold water systems](https://www.hse.gov.uk/legionnaires/hot-and-cold.htm) |
| CO2 action level in an occupied room | consistently above 1500 ppm means poor ventilation; about 1000 ppm ≈ 10 l/s/person | [HSE using CO2 monitors](https://www.Hse.Gov.UK/ventilation/using-co2-monitors.htm) |
| Oil bund capacity (England) | holds 110% of the tank's capacity | [GOV.UK storing oil](https://www.gov.uk/oil-storage-regulations-and-safety/print) |

The code constants these replace in spirit — `rota.MIN_REST_MINUTES`
(11h), `water_safety.HOT_MINIMUM_TENTHS`/`COLD_MAXIMUM_TENTHS`
(50.0°C/20.0°C), `air_quality` CO2 bands (800/1000/1500 ppm),
`fuel_tanks.BUND_RULE_PCT` (110) — agree with the sources above for
the United Kingdom. Wiring them to read the named country setting,
instead of bare constants, is the merger's step; until then treat
them as United Kingdom values, not universal ones.

## User choices (no source — the clinic decides, program must not invent)

Implemented as required fields of `UserChoiceSettings` in
`settings.py`, with no defaults, and wired into the user path:
`intake-screen --choices-file clinic-choices.json` loads the
clinic's own published numbers (missing file/field is an error
naming the choice), staff capacity is a required CLI/CSV input with
no default, and the README workday shows the clinic copying and
editing its choices file. The formerly invented screening constants
and capacity default 25 are removed from that path.

- Eligibility screening band: base amount, per-person amount,
  borderline percent — the clinic's published policy, in its own
  currency. The program records the band; it does not decide
  entitlement.
- Staff capacity (open matters per person).
- Receipt threshold and supervisor-approval threshold for money.
- Small-cell threshold for aggregate reports (privacy choice).
- Attention window in days ("due within N days").

## Operational constants with no external source (user choice if changed)

These are workflow conventions inside the program (stale-after
days, check intervals, attention cut-offs such as
inspection/calibration intervals,
equipment band edges). None names a law or standard today, so none
may be presented as one: each is a clinic/operator choice, listed
here so a reviewer can see there is no hidden sourced rule behind
them. If a clinic's regulator or funder sets one of these, it moves
to the named-country table above with that source linked.

## Ordinary erroneous files

`src/casebridge/import_files.py` is the reusable half: header
mismatch stops the file before any row; a missing cell, an empty
required cell, extra cells and an exact duplicate row are each
reported with line (and cell) in Arabic and English; good rows are
returned once. Date cells use `parse_day_cell`, which refuses
`05/01/2026` with the ISO example instead of guessing.

## Appendix: every remaining numeric constant, classified (2026-12-29)

Generated by grep of module-level numeric constants, then classified by hand.
Equipment declaration specs (`equipment_specs_*`, field/metric defaults and
band edges) and command defaults are operator-choice by the same rule:
no law or standard is named for them in code, so none may be presented
as sourced. Inline attention windows (e.g. `within_days=30`, due-soon
7/14/30 days in report code) are likewise operator-choice. Policy
numbers are clinic choices, never defaults: staff capacity and the
small-cell threshold come from the clinic choices file / required
inputs, retention `within_days` is a required argument, limitation
warning offsets are required on `limitation-add`, the funding
report's overspend margin and ending window are required arguments,
the donation thank target is required on `report-donations`, and
the travel report's decision/payment targets are required
arguments, the petty report's stale-reconciliation target is a
required argument, and the recruitment report's stale-application
target is a required argument, the involvement report's
unanswered-recommendation target is a required argument, and the
pro bono report's stale-offer target is a required argument, and
the safety report's per-severity triage targets are required
arguments, and the backups report's stale-after target is a
required argument, the waste report's full percent is a required
argument, the IT access report's renewal window is a required
argument, the absence cover threshold is required when
approving an absence, marking an annual-report section ready
requires the clinic's own `min_section_chars`, the room booking
duration limits (min/max minutes) are required on every booking,
series and availability search, accreditation readiness
requires the clinic's own `partial_credit_percent` for what a
partial criterion earns, booking an appointment requires
the clinic's own `max_appointment_hours`, the longest clinic
session is the clinic's own `max_session_hours` on every
`session-create`, and the outreach visit maximum
(`max_visit_hours`) is required on every visit and rota series.
None is invented.

### named-country sourced (UK) — 4 constants

| Constant | Value | Class |
|---|---|---|
| `fuel_tanks.BUND_RULE_PCT` | `110` | named-country sourced (UK) |
| `rota.MIN_REST_MINUTES` | `11 * 60` | named-country sourced (UK) |
| `water_safety.HOT_MINIMUM_TENTHS` | `500` | named-country sourced (UK) |
| `water_safety.COLD_MAXIMUM_TENTHS` | `200` | named-country sourced (UK) |

### user-choice (no source) — 0 constants

The former user-choice constants (eligibility base/per-person/
borderline, receipt and supervisor thresholds) are no longer in
code: the clinic writes them in its choices file (field guide
below) and the program invents none of them.

### operator-choice (no external source) — 14 constants

| Constant | Value | Class |
|---|---|---|
| `attention.SEVERITY_ORDER` | `{"high": 0, "medium": 1, "low": 2}` | operator-choice (no external source) |
| `emergency_showers.TEPID_MIN_C_X10` | `160` | operator-choice (no external source) |
| `emergency_showers.TEPID_MAX_C_X10` | `380` | operator-choice (no external source) |
| `fire_dampers.BLADES_CLOSED_FLOOR_PCT` | `95` | operator-choice (no external source) |
| `gas_detectors.ZERO_DRIFT_LIMIT_PCT` | `5` | operator-choice (no external source) |
| `gas_detectors.SPAN_ERROR_LIMIT_PCT` | `10` | operator-choice (no external source) |
| `heating.FLOW_SAFE_MAX_C` | `82` | operator-choice (no external source) |
| `heating.FLOW_CAUTION_MAX_C` | `75` | operator-choice (no external source) |
| `heating.PRESSURE_SAFE_MIN_X10` | `10` | operator-choice (no external source) |
| `heating.PRESSURE_SAFE_MAX_X10` | `25` | operator-choice (no external source) |
| `heating.PRESSURE_CAUTION_MIN_X10` | `12` | operator-choice (no external source) |
| `heating.PRESSURE_CAUTION_MAX_X10` | `22` | operator-choice (no external source) |
| `kitchen_fridges.WARM_LOGS_TO_QUARANTINE` | `2` | operator-choice (no external source) |
| `onboarding.REVIEW_KINDS` | `("day_30", "day_60", "final", "extension")` | operator-choice (no external source) |

Source links re-verified 2026-12-29: all 8 links in this inventory
(and `settings.SOURCES`) resolve with HTTP 200 — RFC 3339, RFC 4180,
RFC 5646, ISO 8601 (NASA), GOV.UK rest breaks and oil storage, HSE
hot/cold water and CO2 monitors. No dead link found. Erroneous-file
handling follows RFC 4180 quoting: an unclosed quote stops the file
with its line named instead of swallowing later rows, a quoted
newline keeps later problem reports on their physical line, a
trailing comma is named as such, and a very long cell imports whole
(never silently truncated).

## Clinic choices file: field guide

The clinic writes its own published numbers once in a JSON choices
file. Every field is required; the program invents none of them.
The numbers below are **shape examples only, not defaults** — copy
the shape, replace every number with your clinic's own.

```json
{
  "eligibility_base_cents": 180000,
  "eligibility_per_person_cents": 65000,
  "eligibility_borderline_percent": 125,
  "staff_capacity": 20,
  "receipt_threshold_cents": 2500,
  "supervisor_threshold_cents": 50000,
  "small_cell_threshold": 5,
  "attention_within_days": 14
}
```

| Field | Meaning (Arabic / English) | Your number comes from |
|---|---|---|
| `eligibility_base_cents` | حد الدخل الأساسي لشخص واحد، بالسنتات / base income limit for one person, in cents | clinic's published screening policy |
| `eligibility_per_person_cents` | المبلغ المضاف لكل فرد إضافي، بالسنتات / amount per extra household member, in cents | clinic's published screening policy |
| `eligibility_borderline_percent` | نسبة الحدّي فوق الحد، 100 = لا نطاق / borderline percent, 100 = no band | clinic's published screening policy |
| `staff_capacity` | أقصى ملفات مفتوحة لعضو فريق / maximum open matters per staff member | clinic's staffing policy |
| `receipt_threshold_cents` | مبلغ يحتاج إيصالًا من عنده، بالسنتات / receipt required at or above, in cents | clinic's finance policy |
| `supervisor_threshold_cents` | مبلغ يحتاج موافقة مشرف من عنده، بالسنتات / supervisor approval at or above, in cents | clinic's finance policy |
| `small_cell_threshold` | أصغر عدد يُعرض دون حجب / smallest report count shown unsuppressed | clinic's reporting/privacy policy |
| `attention_within_days` | أيام ظهور الموعد في تقرير الانتباه / days ahead in the attention report | clinic's diary/review routine |

`settings.missing_choices_message(data)` lists any missing field
in Arabic and English with its shape example and where the
clinic's number comes from, for the merger to wire into the CLI;
`load_user_choices` already appends it to its missing-field error.


## Owner-name rule

The owner's personal name appears only in `LICENSE`, the `pyproject.toml`
author metadata, and the README authorship section. Everywhere else —
code, docs, changelog, messages — decisions are attributed to "the owner".
Reason: the product must read as something any clinic or buyer can own,
not as one person's notebook. Reviewers check that the name does not
return outside those places.
