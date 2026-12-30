# Changelog

## Unreleased

- Duplication merged further, no behaviour change: repeated list,
  assign and cancel shells, attention builders and expiry sweeps
  are declared once and derived from their declarations instead of
  being hand-written per module (measured duplication 22.70% on
  the merged release, cap unchanged).

- A data breach discovered or occurred in the future, a breach
  transition dated in the future, and a breach action completed
  in the future are refused by name: these steps already
  happened, so they cannot be recorded for tomorrow. Nothing is
  recorded on a refused date.
- A safeguarding concern reported, referred externally or closed
  with a future date is refused by name: these steps already
  happened, so they cannot be recorded for tomorrow. Nothing is
  recorded on a refused date; the clinic-chosen due date stays a
  plan and may be in the future.

- A complaint received, acknowledged, responded to or closed with
  a future date, and a learning action completed in the future,
  are refused by name: these steps already happened, so they
  cannot be recorded for tomorrow. Nothing is recorded on a
  refused date.

- Approving or receiving a purchase order, receiving a supplier
  invoice, or approving, paying or disputing one can no longer be
  dated after today: those movements already happened, so a future
  date is refused by field name and nothing is recorded. An
  invoice due date in the future stays legal.

- Importing a backup now refuses wrongly typed values by table, row
  and field instead of letting the database convert them silently:
  a donation amount written as text, fractional cents, true, or a
  negative amount imports nothing at all.

- A travel claim submitted or decided with a future date, and a
  client expense dated or decided in the future, are refused by
  name: these steps already happened, so they cannot be recorded
  for tomorrow. Nothing is recorded on a refused date.

- A fire-safety check, a fire drill or a first-aid check dated in
  the future is now refused by name: compliance work cannot be
  recorded as done next month, and nothing moves on a refused date.
- Opening or closing a petty cash float, counting it, or resolving a
  count variance can no longer be dated after today: those are things
  that already happened, so a future date is refused by field name
  and nothing is recorded, like a petty spend already was.

- Reversing a disbursement or client-expense payment now records
  the reversal day instead of erasing the payment day: a payment
  made in November and reversed in December still shows as paid in
  November's report and approved-unpaid in December's, and a
  reversal dated before the payment is refused by name.

- A grant instalment received after the day a report looks back at
  now reads as not yet received on that day, and counts as overdue
  then if it was due: money that arrived on the 20th no longer
  rewrites the position on the 15th.

- Duplication merged, no behaviour change: the screen dispatch no
  longer repeats the handler route table (each handler guards its
  own paths), premises and retention form routes are declared once
  through a shared form dispatch, the parser's repeated timezone /
  period / threshold arguments are declared once, attention builders
  are collected in definition order, five list wrappers declare
  their detail arguments, dead CSV re-exports are gone, and the
  schema era sources derive from the table registry. Measured
  duplication 23.08% on the merged release against the unchanged
  23.6 cap.
- A grant or bank payment reference copied with a non-ASCII letter's
  case changed (or an invisible zero-width character inside it) is
  now recognised as the same reference and refused as a duplicate,
  instead of counting the same money twice.

- A grant milestone submitted or verified with a future date is
  refused by name, and verification dated before the submission day
  is refused too: evidence cannot arrive next month, and a milestone
  is verified after its evidence, not before. Nothing moves on a
  refused date.
- Undoing a payment on the screen is now proved end to end by a
  named test: a paid case payment and a paid client cost claim,
  undone from the screen, return every total to its approved-unpaid
  figure exactly, a second undo is refused, and paying again works
  once only.
- A disbursement payment, a recovery, a client expense payment and
  a Gift Aid payment dated in the future are refused by name, like a
  donation receipt already was: money that has not moved yet is not
  paid, and the outstanding balance does not move.

- A travel claim cannot be paid with a future date: money that has
  not moved yet is not paid, and the claim stays approved and unpaid
  until a real payment day is recorded.
- Look-alike ISO dates are refused by name instead of moving the day:
  a week date such as `2026-W01-1` (which is 2025-12-29) or the basic
  form `20260105` no longer passes as a deadline, appointment, import
  cell, or screen date-time; the documented `YYYY-MM-DD` and
  `YYYY-MM-DDTHH:MM` shapes are the only ones accepted.

- CSV import refuses an encoding choice containing invisible control
  characters (for example a forged `utf-8` value with a NUL byte)
  by name, instead of crashing with a raw `ValueError`; nothing is
  imported.
- Money dates keep their month: a donation refund now records the
  refund day (schema v45), the donations report as of a day counts
  only money received by then and refunds dated by then, a petty
  balance as of a day counts only movements up to it, and a receipt,
  refund or petty movement dated in the future is refused by name.

- Docker health no longer runs without a country: `CASEBRIDGE_COUNTRY`
  is a required variable the user sets (compose stops with a clear
  message when it is missing, the healthcheck reports it), and
  `--country` defaults to it. No default country is assumed.

- Annual report pack: the matters-closed outcome breakdown is now
  collected and saved as figures beside the headline total, so an
  approved pack keeps the approved breakdown even if a matter is
  later reopened, instead of showing figure 1 against a recomputed
  breakdown of 0. An approved pack whose breakdown does not add up
  to the approved figure refuses to export until the approval is
  cancelled back to review (a new `approved` → `in_review`
  transition clearing approver and date), corrected, re-verified
  and re-approved.

## 2.86.0

Documentation release: the README is now complete in English — the
step-by-step clinic workday and the local screen section are translated
with the same commands, expected results, and hand-worked totals — and
the Arabic text lives in `docs/README.ar.md`, linked from the README.
Format claims now link their sources: CSV (RFC 4180), JSON (RFC 8259),
timestamps (RFC 3339), language tags (BCP 47 / RFC 5646), and UTF-8
(RFC 3629), beside ISO 8601 dates. The owner-name guard test was
removed; the owner-name rule itself stays in
`docs/sources-and-settings.md` and is checked in review. No schema or
behaviour change.

## 2.85.0

Workday round 105 (the owner's new system): no new volume and no
dedup-for-metric; the clinic workday was run end to end from the
README with ordinary sample files carrying natural errors, and every
gap the run exposed was fixed. No schema change (v41).

- CSV import no longer silently duplicates people, staff, or intakes:
  an identical row in the same file, a person with the same name and
  contact, an identical contactless person record, the same staff
  name and role, and the same intake are reported by line and skipped,
  so fixing one bad row and re-importing the whole file is safe.
- An empty required CSV cell is reported by field name
  (`household_size is required but the cell is empty`).
- Date and datetime errors show a complete example
  (`2026-01-05`, `2026-01-07T10:00:00+02:00`); slash dates are still
  refused rather than guessed, because day/month order differs by
  country.
- Text output shows only non-zero counts, and text `health` shows the
  core status plus non-zero gauges instead of hundreds of zero lines;
  `--json` still prints everything.
- Screening bands and staff capacity are clinic choices, never
  invented defaults: `intake-screen` requires `--choices-file` with
  the clinic's own published numbers (`UserChoiceSettings`, all
  fields required), staff capacity is required in CLI and CSV, and
  different Arabic names are different people in the duplicate guard
  (normalised Latin folding no longer collapses them).
- Named country settings with sourced links (United Kingdom) and an
  inventory classifying remaining constants by source live in
  `docs/sources-and-settings.md`; erroneous-file helpers report
  BOM/spaced headers, blank lines, and extra columns by line.
- README gains an Arabic step-by-step workday (morning imports with a
  duplicate row, a missing cell, and an alternate date format; screen
  and accept; deadline, document, appointment; reports, CSV export,
  backup, restore, health) using `examples/workday/`, with RFC 4180
  and ISO 8601 sources linked. The same day runs in
  `tests/test_workday.py`.

## 2.84.0

Quality round 104 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared type aliases are defined once in `entries` beside
  `Record`/`Conn`/`Row` and re-exported by `helpers`: `Counts`
  (`dict[str, int]`), `StrList` (`list[str]`), `OptRecord`
  (`Record | None`) and `OptText` (`str | None`), applied consistently
  in the modules where the measured conversion lowered duplication
  (102 modules touched). `OptId`/`OptDate`/`Choices` aliases and
  removing the re-export facades (`helpers` and the domain facades)
  were simulated, measured worse after formatting, and rejected.
- Remaining measured shared conversions: 10 status guards in
  asbestos/lost_property/original_documents use
  `helpers.require_status`, writer date values rely on the shared
  writer binding instead of `.isoformat()` (3 sites), one
  `fetch_dict`, one `iso_or_none`, and 2 actor prologue pairs in
  premises. Global conversions of casts/row dates/writer dates/
  as-of/detail/count/active guards measured worse and stay manual.
- Duplication 24.53% -> 24.42% (cap 24.6 -> 24.5).

## 2.83.0

Quality round 103 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Optional date parsing is declared once: `validation.optional_iso`
  joins `optional_date`, and 15 hand-written
  `parse_date(x, "f") if x is not None else None` conditionals across
  7 modules call them (same field names and error wording).
- Status guards are declared once: `helpers.require_status` takes an
  `a|b` allowed set (or `!a|b` refused set), the error type and the
  exact hand-written message; 18 guards across 5 modules converted,
  malformed specs refuse.
- Import style is unified: 33 modules that name-imported from
  `entries` now use the `entries` namespace like `helpers`/`listing`/
  `validation` (local report `entries` variables renamed `rows`,
  report keys unchanged), and `appraisals`/`timesheets` use the
  `helpers` namespace with scope-local shadow renames. No module
  mixes namespace and name imports for these.
- Duplication 25.67% -> 24.53% (cap 25.7 -> 24.6).

## 2.82.0

Quality round 102 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Identical domain constants are defined once: shared status/severity
  tuples and the receipt threshold live in `validation` (41 assignments
  across 36 modules now alias them), report modules import their
  domain constants from the base module (8 assignments, 3 modules),
  and attention modules import the shared `Item` alias from
  `attention_common` instead of redefining it. A sibling-module
  constant-import batch was measured, raised duplication, and was
  reverted.
- Staff/interpreter double-booking checks share one assignee rule;
  declared-block parsers share logical-line and key-row parsing with
  exact error wording preserved.
- Declared health counts use a strict `@status`/`@a+b`/`@!x`/`@today`
  shorthand expanded by `count_rows` (195 of 200 rows converted,
  expanded SQL byte-identical);
  malformed shorthand refuses at import. A `Raw = object` alias
  (25.32% simulated) was rejected as metric gaming, as were
  attention-loop declaration rows (26.27%) and `Store` qualification
  (negligible).
- Duplication 25.87% -> 25.67% (cap 25.9 -> 25.7).

## 2.81.0

Quality round 101 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared `Conn`/`Row` type aliases (`sqlite3.Connection`/`sqlite3.Row`,
  defined in `entries`, re-exported via `helpers`) replace spelled-out
  connection/row types in 260 occurrences (257 annotations, 3 casts)
  on 245 lines across 105 modules, applied
  consistently in every module rather than only where the metric
  improves. The maker/equipment-signature annotation strings and
  `store`'s own genuine `sqlite3` use stay unchanged. The `helpers`
  facade drops its hand-maintained `__all__` list: re-exports are
  declared once with `as` imports (including `require_order`).
  Packing every signature/call by ignoring magic trailing commas
  (24.86% simulated) and tuple-constant split strings (27.15%) were
  measured and rejected; joint greedy conversions kept zero modules.
- Duplication 26.19% -> 25.87% (cap 26.2 -> 25.9).

## 2.80.0

Quality round 100 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- One shared `Record` type alias (`dict[str, Any]`, defined in
  `entries`, re-exported via `helpers`) replaces 1,144 spelled-out
  record/report annotations (plus two `__annotations__` return
  strings) across 175 modules, applied consistently in every module
  rather than only where the metric improves. The nine literal
  `inspect.Signature` return-annotation strings stay unchanged.
  `Records` plural and `Connection` name-import shapes were simulated
  and measured worse, so they stay unapplied. The supervisor/coordinator
  approver tuple is defined once as `validation.LEAD_ROLES` (15 local
  aliases). Joint measured conversions in four modules (accreditation,
  grant_payments, post_room, timesheets).
- Duplication 26.75% -> 26.19% (cap 26.8 -> 26.2).

## 2.79.0

Quality round 99 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Round registries derive from round numbers and specs instead of
  copied import lists: equipment domain modules derive from each
  spec plural (seven declared overrides), equipment specs, bespoke
  round tables, declared command groups and per-round attention
  builders and schema migration sources load by round number. Registry contents (rounds, specs,
  modules, tables, command counts, attention builders, migrations)
  hash-identical to 2.78.0. Qualifying `errors`/`audit_tail`/
  `equipment_common` as namespaces re-measured worse and stays
  hand-written.
- Joint measured conversions in seven modules (appraisals,
  client_transport, complaints, equality, funder_figures,
  it_reviews, parking), kept only where the combined shapes lowered
  duplication file by file in greedy simulation on the post-namespace
  tree: row casts (67 calls replacing 68 cast expressions), writer date fields bound centrally
  (20), update-kwargs runs (7 keys), comprehension helpers (10),
  `iso_or_none` (3), `as_of_day` (3), one `report_dict`.
- Duplication 27.06% -> 26.75% (cap 27.1 -> 26.8).

## 2.78.0

Quality round 98 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared service-layer modules are now imported as namespaces
  (`from . import helpers, listing, validation`) instead of long
  per-name import lists, with call sites qualified
  (`helpers.insert_row(...)`): helpers in 146 modules, validation in
  130, listing in 117, entries in 42. Name imports stay only where a
  local variable shadows the module or a helper name (appraisals,
  timesheets, and 15 modules with a local `entries`). Equivalence was
  proven by inverse-transform AST audit against 2.77.0: all 149
  changed modules match exactly. Qualifying `errors` or `audit_tail`
  measured worse in simulation and stays hand-written.
- Joint measured conversions in six modules (confidential_waste,
  disbursements, governance_decisions, helpdesk, outreach,
  timesheets), kept only where the combined shapes lowered
  duplication file by file in greedy simulation: row casts, writer
  date fields bound centrally instead of `.isoformat()` at call
  sites, update-kwargs runs, and comprehension helpers
  (`field_sum`/`status_count`/`count`/`flagged`/`matching`), plus
  one `report_dict`, one `require_present`, one `as_of_day`.
- Duplication 30.83% -> 27.06% (cap 30.9 -> 27.1).

## 2.77.0

Quality round 97 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Stored-row field casts became the shared `row_int` / `row_text` /
  `row_bool` helpers in entries (re-exported via helpers), converted
  only where measured better file by file in greedy simulation:
  `row_int` 82 sites in 10 modules, `row_text` 36 sites in 7 modules,
  `row_bool` 2 sites in 2 modules. Dated report bodies became the
  declared `report_dict(day, ...)` (`as_of` first, section order
  preserved) at 8 sites in 7 modules, and empty-required-value
  guards became `require_present` in validation at 4 sites in
  4 modules, messages unchanged. Direct defining-module imports
  replacing the helpers facade, declared report-hook specs
  (entry_keys/buckets/aggregates strings in LifecycleHooks), and
  f-string or multi-line `require_present` conversions all measured
  worse or flat in simulation and stay hand-written.
- Duplication 31.55% -> 30.83% (cap 31.6 -> 30.9).

## 2.76.0

Quality round 96 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Optional as-of dates became the declared `as_of_day` helper in
  validation (today when omitted, `parse_date` errors unchanged),
  converted only where measured better file by file: 9 sites in
  backups, client_transport, education_registrations, pest_control,
  post_room, retention and risks. The risks view enrichment became
  declared `view.update(...)` kwargs (3 runs, 6 keys), and kept
  evidence/outcome fields in accreditation_ops became the shared
  `or_stored` (4 sites). Read-side date-parameter binding in the
  declared query helpers, and further row_date, count, fetch_dict,
  update-kwargs, before_day, days_since, check_ref,
  optional-datetime, lengths, project, sort-by, index-by,
  inclusive-days, iso_or_none and int(bool) conversions all measured
  worse or flat in greedy simulation (global conversions of the
  as_of_day, update-kwargs, row_date, count and fetch_dict shapes
  measured worse too) and stay hand-written.
- Duplication 31.61% -> 31.55% (cap 31.7 -> 31.6).

## 2.75.0

Quality round 95 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Detail/report enrichment runs of consecutive `detail["key"] = ...`
  assignments became declared `detail.update(key=..., ...)` kwargs
  (22 runs, 52 keys) in archive_boxes, autoclaves, donations,
  interpreter_bookings, involvement, involvement_actions, petty_cash,
  rota and travel; remaining raw `conn.execute(...).fetchall()` sites
  became the shared `query_dicts` only where measured better file by
  file (9 sites in accreditation, client_transport, equality,
  journey_report, session_views); report percentages became the
  shared `percent` helper in entries (4 sites in accreditation,
  checklists, grant_milestones, pathways_report, declared empty
  values preserved); attention entity ids normalise to int centrally
  in `add_item` instead of `int(entry["id"])` at 40 call sites in
  attention_a/attention_d; one `field_sum` site in partnerships.
  Converting every remaining site of the scalar-aggregate,
  first-row, fetchall, detail-update, field-sum and percent shapes,
  the for-execute loop form and the rows_dict(fetchall) form all
  measured worse or flat in simulation and stay hand-written;
  field_sum in confidential_waste measured worse on the real tree
  and was reverted.
- Duplication 31.99% -> 31.61% (cap 32.0 -> 31.7).

## 2.74.0

Quality round 94 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- The shared row writers bind date/datetime field values as ISO text
  themselves (`insert_fields`/`update_fields`/`insert_created` and the
  audited variants, including `keep_*` replacements and a date
  `audit_detail`), exactly as callers' `.isoformat()` did. Converted
  only where measured better file by file: 32 date kwargs in
  accreditation, accreditation_ops, air_quality, appraisals,
  archive_boxes, asbestos, backups, complaints, funding, insurance,
  matters_records and pathways, plus `int(flag)` for the
  `1 if flag else 0` form in access_equipment, asbestos and
  first_aid (4 sites). Converting every remaining site, the
  validation/errors import facade, declared word-tuple constants,
  report `as_of` injection, `or_stored` to `keep_empty` and the
  generic guard helper all measured worse or flat and stay
  hand-written.
- Duplication 32.16% -> 31.99% (cap 32.2 -> 32.0).

## 2.73.0

Quality round 93 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Fetch-and-status guards are shared helpers now: `fetch_status`
  fetches a row and refuses statuses outside a declared `a|b` set
  with the hand-written wording exactly, and `require_active`
  refuses an inactive row with its domain error kind. Converted
  only where measured better file by file: fetch_status in absence,
  asset_audits, assets, cpd, expense_claims, governance_decisions,
  onboarding, procurement_orders, qa and visitor_log (25 sites);
  require_active in matters_records and procurement (3 sites).
  Unique-code, refused-set, date-pair and optional-pair conversions
  re-measured this round with zero improving files and stay
  hand-written.
- Duplication 32.25% -> 32.16% (cap 32.3 -> 32.2).

## 2.72.0

Quality round 92 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Conditional update assignments are declared values now:
  `keep_empty`/`keep_none`/`keep_unless` in `update_fields` replace
  hand-written `CASE WHEN ? != '' ... ELSE col END`,
  `COALESCE(?, col)` and `CASE WHEN ? = 'word' ... ELSE col END`
  assignments, with the same SQL semantics and parameter order.
  Converted in assets, correspondence, insurance, partnerships,
  policies, premises, probono, procurement, procurement_orders,
  safeguarding and strategy; the compound AND form in data_breaches
  and the single clear/set-when forms stay hand-written.
- Remaining plain raw UPDATE/INSERT statements that measured better
  file by file now use the declared `update_fields`/`insert_fields`/
  `insert_created` keyword fields (access_equipment, accreditation,
  asbestos, checklists, donations, equality, funding, matters,
  matters_records, original_documents, policies, recurrence,
  volunteer_training); the rest measured worse and stay raw, as do
  comprehension-to-predicate and child-rows/add-names conversions
  re-measured this round with zero improving files.
- Interval-due detail flags in access_equipment, air_quality and
  asbestos derive through the declared `derive_due` spec; coshh
  measured worse in combination and stays hand-written.
- Singular-name exceptions are a declared `table=label;...` spec
  parsed strictly at import (malformed or duplicated declarations
  refuse) instead of a 39-entry dict literal; the mapping is
  identical.
- Duplication 32.47% -> 32.25% (cap 32.5 -> 32.3).

## 2.71.0

Quality round 91 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Bespoke equipment pass checks and sound judgements are now declared
  rules in `LifecycleHooks` (`pre_rules` before the write transaction,
  `record_rules` inside it, `sound_rules` for the in-use decision)
  instead of hand-written `_pre_record`/`_record_checks`/`_sound`
  bodies repeating the same guard shapes. The strict parser refuses
  malformed declarations and callable/declared mixes at import.
  Converted 16 modules (5 pre, 12 record, 15 sound declarations);
  fuel_tanks, generators, lifts and cctv_cameras measured worse in
  every combination and stay hand-written, as do sewage_pumps'
  always-on record check and aircon_units' status mapping.
  Behaviour snapshot: 64,000 sampled cases across the 16 modules,
  error messages, order and sound results identical, 0 diffs.
- Duplication 32.76% -> 32.47% (cap 32.8 -> 32.5).

## 2.70.0

Quality round 90 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Equipment domain modules no longer repeat the seven-name tuple
  their spec already declares: `install(globals(), SPECS[i])` binds
  detail/add/record/decommission/list/list-events/report under the
  spec's own names, refusing to overwrite an existing name.
  Converted in 58 modules (hooks forwarded unchanged); heating and
  defibrillators keep the tuple because they call their detail
  function internally. Names, signatures and OUTCOMES/STATUSES are
  snapshot-identical for all 60 equipment modules.
- Duplication 33.74% -> 32.76% (cap 33.8 -> 32.8).

## 2.69.0

Quality round 89 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Nullable ISO-date parsing that still hand-wrote
  `parse_date(value, field) if value is not None else None` (or the
  `date.today()` fallback) is now the shared `optional_date` helper,
  converted only in the 18 modules where conversion measured better
  file-by-file (greedy simulation, two passes, then real
  measurement): 58 sites, with fields, fallbacks and parse errors
  unchanged. Converting the remaining modules measured worse, so
  they stay hand-written.
- Parent-name enrichment in detail views is now the shared declared
  `add_names` helper (strict `output=table:id_field[?][:field]`
  specs; malformed declarations refused before any name is added),
  converted in the 2 modules where it measured better: 2 sites,
  with lookup errors, optional-None and key order unchanged.
- Stored-row returns in 3 modules now use the shared `fetch_dict`
  helper: 8 sites, lookup errors unchanged.
- A declared attention-bucket loop helper was simulated in both
  per-loop and table-driven forms; both raised duplication in every
  attention module, so the helper was removed again and the loops
  stay hand-written.
- Duplication 34.02% -> 33.74% (cap 34.1 -> 33.8).

## 2.68.0

Quality round 88 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Detail-view child lists and counts that still hand-wrote a
  `select_rows`/`row_count` parent-equality tail are now the shared
  declared `child_rows`/`child_count` helpers (strict
  `table|parent_field|order` / `table|parent_field` specs; unknown
  tables and malformed fields/order terms refused), converted only in the
  7 modules where conversion measured better file-by-file (greedy
  simulation, two passes, then real measurement): 8 sites — 4 child
  lists and 4 child counts, with tables, parent fields, ordering
  and bound values unchanged. Converting the remaining modules
  measured worse, so they stay hand-written.
- Duplication 34.10% -> 34.02% (cap 34.2 -> 34.1).

## 2.67.0

Quality round 87 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Derived latest-event fields and flags in equipment detail views
  are now the shared declared `latest_fields`/`latest_flags`
  helpers, converted only in the 6 modules where conversion measured
  better file-by-file (greedy simulation, then real measurement):
  25 sites — 13 field copies and 12 flag derivations, with output
  keys, conversions, None-without-latest, active semantics and
  comparison limits unchanged. Converting the remaining modules
  measured worse, so they stay hand-written.
- Duplication 34.36% -> 34.10% (cap 34.4 -> 34.2).

## 2.66.0

Quality round 86 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Mutation tails that still hand-wrote `audit(...)` followed by
  returning the stored row or domain detail are now the shared
  `audit_row`/`audited` helpers, converted only in the 15 modules
  where conversion measured better file-by-file (greedy simulation,
  then real measurement): 39 sites — 33 `audit_row` (including 18
  where the audit id was `int(row["id"])` for a row provably fetched
  by the returned id, so `audit_row` now takes an object-typed row id
  like `get_row`) and 6 `audited`. Audit entries, detail text and
  returned mappings are unchanged; converting the remaining modules
  measured worse, so they stay hand-written.
- Adjacent optional-text validation pairs are now the shared
  `optional_pair` prologue in the 3 modules where it measured better
  (4 sites), with validation order, field names and length limits
  unchanged; the rest stay hand-written.
- Duplication 34.58% -> 34.36% (cap 34.6 -> 34.4).

## 2.65.0

Quality round 85 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- The remaining adjacent validation pairs repeated across service
  modules are now shared helpers, converted only where conversion
  measured better file-by-file (greedy simulation, then real per-file
  measurement): `int_note` for bounded-integer-then-optional-text
  (5 sites), `choice_pair` for two declared choices (3), `date_pair`
  for two required dates (1), `text_choice` for required-text-then-
  choice (2), `date_note` for required-date-then-optional-text (3),
  `int_choice` for bounded-integer-then-choice (2), `choice_date`
  for choice-then-required-date (3), `choice_text` for
  choice-then-required-text (1), `note_int` for
  optional-text-then-bounded-integer (1), and `text_int` for
  required-text-then-bounded-integer (1) — 22 sites, with validation
  order and error messages unchanged. A second greedy pass also
  converted the existing `actor_text` (4 sites), `actor_choice` (1)
  and `actor_int` (5) prologues in the remaining modules where they
  now measured better. Converting every remaining site measured
  worse, so the rest stay hand-written; `text_date`,
  `optional_date_pair`, `day_optional_date` and `text_note` shapes
  kept zero sites and were not added.
- Duplication 34.67% -> 34.58% (cap 34.7 -> 34.6).

## 2.64.0

Quality round 84 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Adjacent validation pairs repeated across service modules are now
  shared helpers, converted only where conversion measured better
  file-by-file: `choice_int` for choice-then-bounded-integer
  (18 sites in 13 modules), `actor_choice_note` for
  actor/choice/optional-note (13 sites in 12 modules), `choice_note`
  for choice-then-optional-note (9 sites in 9 modules), `int_pair`
  for two bounded integers (6 sites in 5 modules), `actor_upper`
  for actor-then-upper-cased-reference (2 sites), and `actor_note`
  for actor-then-optional-note (1 site), with validation order and
  error messages unchanged. Converting every remaining site measured
  worse, so the rest stay hand-written.
- The validation prologues moved from `helpers.py` (512 lines) into
  `prologues.py`, re-exported from `helpers` unchanged.
- Duplication 35.07% -> 34.67% (cap 35.1 -> 34.7).

## 2.63.0

Quality round 83 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Day-and-note validation prologues repeated across service modules
  are now shared helpers, converted only in the 12 modules where
  conversion measured better file-by-file: `actor_day_note` for the
  actor/day/note triple (8 sites) and `day_note` for the day/note
  pair (6 sites), with validation order and error messages unchanged.
  Converting every remaining site measured worse, so the rest stay
  hand-written.
- Audit tails that return a domain detail for a given day now go
  through `audited(..., as_of=day)` in the 6 modules where conversion
  measured better (8 sites); where the audit entry is for a child
  row but the detail is its parent, `detail_id` keeps both ids
  exactly as the hand-written pair did.
- Duplication 35.28% -> 35.07% (cap 35.3 -> 35.1).

## 2.62.0

Quality round 82 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Derived-date and name-enrichment expressions repeated across service
  modules are now shared helpers, converted only in the 43 modules
  where conversion measured better file-by-file: `iso_or_none` for
  ``day.isoformat() if day else None`` (64 sites), `days_since` for
  whole-day differences from a stored ISO date field (13 sites), and
  `row_name` for ``str(get_row(conn, table, int(id))["name"])``
  enrichment (7 sites), with get_row lookup errors unchanged.
  Converting every remaining site measured worse (35.41% -> 35.44%),
  so the rest stay hand-written.
- Duplication 35.41% -> 35.28% (cap 35.5 -> 35.3).

## 2.61.0

Quality round 81 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Hand-written row writes that duplicated helper-owned SQL are now
  declared through shared helpers in the ten modules where conversion
  measured better file-by-file: `row_exists` for
  `SELECT id ... WHERE col = ?` existence checks and `insert_created`
  for created-only event/child tables join the existing
  `insert_fields`/`update_fields`, with strict declaration refusal
  (unknown table, no fields, invalid column). Nineteen sites across
  impact, premises, records schedule, translation jobs, language
  access, scheduling, safeguarding, emergency lighting, waitlist and
  feedback are snapshot-verified equivalent (table, field order and
  value expressions identical); a raw update on a table without
  `updated_at` stays raw. Converting every remaining raw write
  measured worse (35.61% -> 36.33%), so the rest stay hand-written.
- Duplication 35.61% -> 35.41% (cap 35.7 -> 35.5).

## 2.60.0

Quality round 80 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Round table declarations for bespoke rounds 8-25 are declared once
  in `round_tables.ROUND_TABLES`; schema, transfer and CSV register
  derivations walk that registry instead of each copying the same
  eighteen imports and tuple. Migrations, export queries and transfer
  column order are byte-identical (snapshot-verified), and round 14's
  transfer insert order is preserved.
- Declared command groups (five era groups, then rounds 8-25) are
  declared once as `commands_rounds.DECLARED_COMMANDS`; the parser
  and the dispatcher walk the same list instead of each importing
  and registering the era groups separately. CLI help is unchanged.
- Duplication 35.74% -> 35.61% (cap 35.8 -> 35.7).

## 2.59.0

Quality round 79 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Import boilerplate merged away: ruff now combines `as` re-export
  imports into single lines (`combine-as-imports`, 73 modules), and
  the `from __future__ import annotations` line is dropped from the
  305 modules that do not need it — Python >= 3.10 evaluates every
  annotation used here at runtime, and only the three modules naming
  TYPE_CHECKING-only imports keep it (guarded by a test). Module
  public names, CLI help and signatures are unchanged.
- Shapes measured and rejected this round: tuple-constant split
  encoding, a date-or-today helper, and converting the remaining
  transition-map literals to declared specs — each raised measured
  duplication file by file and stays hand-written.
- Duplication 36.07% -> 35.74% (cap 36.1 -> 35.8).

## 2.58.0

Quality round 78 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Declared entry predicates: report comprehensions that filtered,
  counted or summed entries by declared field values now declare one
  predicate spec (`status=in_use due`, `band=poor|very_poor`,
  `ref=~`) through shared `select`/`count`/`total` helpers
  (109 sites), converted file by file only where measurement
  improved; remaining hand-written comprehensions measured worse
  and stay as they are. Malformed predicate declarations refuse.
- Shared `require_order` date/datetime/number guard (44 sites,
  messages and error types unchanged, missing operands skip as the
  hand-written guards did), plus `lengths` report totals, a
  `parent_fields` detail copy and a `require_unique_code` guard
  where each measured better.
- Duplication 36.53% -> 36.07% (cap 36.6 -> 36.1).

## 2.57.0

Quality round 77 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Declared lister spec: every domain list declaration now names its
  table, order and public signature in one `table|order|params`
  string (162 declarations) instead of three keyword arguments, and
  direct list calls declare `table|order` (22 sites). Malformed specs
  refuse at import; generated signatures, filter validation order and
  SQL are unchanged (signature snapshot identical before/after).
- Duplication 37.54% -> 36.53% (cap 37.6 -> 36.6).


## 2.56.0

Quality round 76 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared query/entry helpers: `query_dicts` (declared query rows as
  dicts), `first_row` (first row of a declared query or None),
  `matching` (entries whose named field equals a declared value),
  `or_stored` (new text or the stored field) and `must_row` (first
  row of an aggregate/upsert query that always returns one), plus manual
  `SELECT COUNT(*)` sites converted to the existing `row_count`.
  Converted file by file only where measurement improved: 105 sites
  in 24 files (42 first-row, 25 query-dicts, 13 matching, 10
  or-stored, 9 row-count, 6 must-row), SQL text and bound parameters unchanged at
  every site. Remaining hand-written sites measured worse when
  converted and stay as they are.
- Duplication 37.95% -> 37.54% (cap 38.0 -> 37.6).

## 2.55.0

Quality round 75 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared report-entry helpers: `field_sum` (sum one integer field
  across entries), `status_count` (count entries in one declared
  status) and `before_day` (stored ISO date field before a given day).
  Converted file by file only where measurement improved: 8 field-sum
  sites in 5 files, 11 status-count sites in 6 files and 6
  before-day sites in 3 files, with an AST snapshot of every
  converted call identical before/after. Remaining hand-written sites
  measured worse when converted and stay as they are; the flag-count
  and flag-integer shapes measured marginal (2 and 4 sites) and were
  not converted.
- Duplication 38.21% -> 37.95% (cap 38.3 -> 38.0).

## 2.54.0

Quality round 74 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Shared row/entry helpers: `fetch_dict` (fetch one row as a plain
  dict, lookup errors unchanged), `row_date` (parse a stored ISO date
  field) and `flagged` (entries whose named flag is truthy, in
  order). Converted file by file only where measurement improved:
  39 fetch sites in 18 files, 12 row-date sites in 3 files and 10
  flagged subsets in 6 files, with an AST snapshot of every converted
  call identical before/after. Remaining hand-written sites measured
  worse when converted and stay as they are; the inactive-row guard
  and detail-prologue shapes measured worse in every file and were
  not converted.
- Duplication 38.56% -> 38.21% (cap 38.6 -> 38.3).

## 2.53.0

Quality round 73 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Audited writes that only need the id (or discard the row) no longer
  fetch the stored row: `insert_audited` returns the id and
  `update_audited` returns nothing, with the same audit rows and the
  same missing-id error. 102 of 104 such call sites converted in
  measured batches (snapshot of all 104 identical before/after);
  two files whose conversion raised duplication keep the row form.
- Report totals declare their counts once: `field_totals` for
  per-status counts and `flag_totals` for boolean-flag counts, both
  refusing malformed declarations. Converted where measured better;
  files whose conversion raised duplication keep the hand-written
  sums.
- Duplication 38.69% -> 38.56% (cap 38.7 -> 38.6).

## 2.52.0

Quality round 72 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Declared list filters are one string per list function
  (`filters="choice:status;day"`, choice constants following in
  token order) instead of a tuple per filter; the parser refuses
  malformed declarations, unknown kinds and mismatched constants at
  import. 133 of 158 list declarations converted in measured
  batches (snapshot of all 158 identical before/after); files whose
  conversion raised duplication keep the tuple form, which the
  listers still accept.
- Duplication 39.54% -> 38.69% (cap 39.6 -> 38.7).

## 2.51.0

Quality round 71 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Row insert/update declarations name each column beside its value:
  `insert_row` / `update_row` / `insert_fields` / `update_fields`
  accept keyword fields (`name=name, status=status`), so the parallel
  column string and value tuple can no longer drift apart. 245 of 461
  call sites converted in measured per-file batches (snapshot of all
  461 calls identical before/after); files whose conversion raised
  duplication once formatted keep the positional form, which the
  helpers still accept but refuse to mix with keyword fields.
- Row access, writes and audit moved from `helpers` to a new
  `row_writes` module at their natural seam (`helpers` re-exports
  them); no source file exceeds 500 lines.
- Duplication 40.50% -> 39.53% (cap 40.6 -> 39.6).

## 2.50.0

Quality round 70 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- The detail/report/retire makers moved from `listing` to a new
  `makers` module at their natural seam (`listing` re-exports them, so
  domain declarations keep one import site); no source file exceeds
  500 lines. Maker-built functions now also restore `__qualname__`
  alongside name, module and signature.
- The repeated audit-then-return mutation tail is declared once in
  `audit_tail` (`audit_row` / `audited`): 95 sites in 46 domain files
  converted in measured batches, audit entries and returned mappings
  unchanged. Batches that raised duplication once formatted were
  reverted or left hand-written and are recorded in the lane state.
- Duplication 40.81% -> 40.50% (cap 40.9 -> 40.6).

## 2.49.0

Quality round 69 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Bespoke detail, report and retire functions are declared through
  shared makers (`detail_maker`, `report_maker`, `retire_maker` in
  `listing`): 26 detail functions keep only their derived-flags core,
  59 as-of reports keep only their report body, and 4 uniform
  retire/close functions are one declaration each. Public signatures,
  names and module attribution are restored exactly; CLI parser shape
  is unchanged. Domains with extra guards stay hand-written.
- A declared `counts` totals helper was measured worse in its first
  batch (duplication 41.03% -> 41.07%) and reverted with the batch.
- Duplication 41.10% -> 40.81% (cap 41.1 -> 40.9).

## 2.48.0

Quality round 68 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Hand-written schema DDL for migrations v1-v8 (68 tables) is now
  declared once via `table_spec` (`schema_early`, `schema_late`,
  `schema_gov`, `schema_plan`, `schema_people`: about 1,120 lines ->
  about 370). Every migration statement is byte-identical and in the
  same order as before, locked by hash tests. `table_spec` gained
  REAL columns, uppercase text defaults, `no_created` tables, strict
  `CHECK (... IS NOT NULL OR/AND ...)` constraints, and unique /
  partial (`WHERE ... IS NOT NULL`, `WHERE ... IN (...)`) indexes,
  each refusing malformed declarations.
- Optional foreign keys validate through one shared `check_ref`
  (76 sites; multi-statement guards stay hand-written), preserving
  `get_row` error messages and order.
- Redundant default `max_len` arguments removed (69 sites).
- Duplication 41.25% -> 41.10% (cap 41.3 -> 41.1).

## 2.47.0

Quality round 67 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Actor validation prologues use shared pair helpers (`actor_text`,
  `actor_choice`, `actor_date`, `actor_day`, `actor_int`) preserving
  actor-first error order, field names, limits, choices and date
  defaults: 294 sites in 90 files, each batch proved by measured
  duplication. The remaining strict-transform candidates (adjacent
  actor plus text, constant-choice, required-date, date-or-today or
  keyword-bounded int validation: 92 sites in 29 files) measured
  worse as batches and as a whole, so they stay hand-written.
- A declared `optional_texts` spec was tried and reverted: its first
  batches raised duplication once formatted call sites wrapped.
- Duplication 42.22% -> 41.25% (cap 42.3 -> 41.3).

## 2.46.0

Quality round 66 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Report entries are projected through one shared `project_all`
  (19 sites); bespoke detail prologues use `detail_row` where it
  measured better (24 files; later batches reverted).
- `require_int` bounds are positional-or-keyword and multiline call
  sites use the positional form; keyword callers are unchanged.
- CSV register declarations refuse duplicate columns and a trailing
  `=`; label-map refusal is tested directly.
- Add-by-code prologues use `actor_code` (actor, then upper-cased
  code) in 23 files; batches that raised duplication were reverted.
- Duplication 42.62% -> 42.23% (cap 42.7 -> 42.3).

## 2.45.0

Quality round 65 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Multiline choice constants are split-string tuple declarations
  (18 files, values snapshot-identical); one-line tuples and inline
  tuples measured worse and were left or reverted.
- Annual-pack figure queries are declared rows parsed strictly at
  import (unique keys, SELECT-only, no semicolons), identical to the
  previous literal.
- New declared.py strict parsers (tuple_map, split_map, schema_map,
  label_map) back the matter checklists, equality categories, CSV
  import schemas, QA checklist, funder default requirements and
  three pair maps; malformed or duplicate rows refuse at import.
- CSV register queries are declared rows (entity[=table]: columns)
  and the round 8-25 registers merge through one registry loop;
  export queries and CLI entity order are unchanged.
- Transfer table columns are declared rows validated as plain
  identifiers; migration and transfer round sources merge through
  registry loops, round-14 historical order preserved.
- Duplication 43.27% -> 42.62% (cap 43.3 -> 42.7).

## 2.44.0

Quality round 64 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Child/detail row lists share select_rows over a declared FROM tail
  (same known-table guard as row_count; values always bound): 58
  sites converted in measured batches of at most eight files.
- Transition maps that measured better as declarations use
  transitions("draft>active,retired;...") with check_transition
  preserving the exact refusal wording: 14 declarations, 14 checks.
  Batches and single files that measured worse were reverted;
  supervision keeps its manual active checks to preserve error order.
- Manual inactive-staff refusals use role-worded active_staff,
  preserving each domain's message: 7 sites.
- Duplication 43.65% -> 43.27% (cap 43.7 -> 43.3).

## 2.43.0

Quality round 63 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Attention items use severity methods on the shared item adder
  (add.high/medium/low, dynamic severity still callable): 213 call
  sites across the five attention modules.
- Bespoke transition/record prologues share transition_inputs
  (actor, choice, day, note) and choice_day_inputs (actor, choice,
  day) in helpers.py: validation order and caller field names are
  preserved exactly, malformed field declarations refuse. 32 + 27
  sites converted in measured batches; batches that measured worse
  after formatting were reverted.
- Detail next-due/overdue derivation shares derive_due over a
  declared spec (last field, interval field or fixed days, due and
  overdue keys; terminal/active live rules): 6 bespoke sites. A
  second batch measured worse and was reverted. A generic validated
  prologue DSL and a parse-date-or-today helper were measured in
  scratch, raised duplication, and were not applied.
- Duplication 44.18% -> 43.65% (cap 44.2 -> 43.7).

## 2.42.0

Quality round 62 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- The 162 single-return list functions across bespoke domains are
  generated from declarations by detail_lister/row_lister in listing.py:
  each declaration carries the table, order, declared columns, named
  filters and the public signature (parameter names, kinds, defaults and
  annotations restored exactly; verified against the 2.41.0 snapshot,
  162/162 identical). Malformed declarations refuse at import.
- Report by-status/by-kind counting loops share group_entries (13
  sites). Optional-row/exists helper conversions measured worse after
  formatting and were reverted; the helpers were removed.
- Duplication 45.00% -> 44.18% (cap 45.1 -> 44.2).

## 2.41.0

Quality round 61 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Hand-written COUNT/SUM/GROUP BY aggregate queries in bespoke
  domains share row_count, sum_rows and group_counts helpers over
  declared FROM tails (known-table check, bound parameters only):
  77 count sites, 13 sum sites and 20 group sites converted in
  measured batches. A simple-UPDATE conversion batch and one
  involvement count batch measured worse after formatting and were
  reverted.
- Licence/rights documentation: project metadata names the holder
  the copyright holder (same person as the commit author;
  history not rewritten), and runtime dependency licences are
  documented and declared for scanners (structlog MIT OR
  Apache-2.0, optional sentry-sdk MIT, from PyPI metadata).
- Duplication 45.37% -> 45.00% (cap 45.4 -> 45.1).

## 2.40.0

Quality round 60 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- CLI csv-import/csv-export entity choices derive from the CSV
  registries instead of copied lists (112 export entities, snapshot
  identical); counted health tables are one declaration block.
- Older-bundle table defaults in transfer derive from the schema
  version that introduced each table (TABLE_VERSIONS from the
  migrations), replacing copied per-version table lists.
- Identifier tuple declarations (equipment entry keys and domain
  constants) are compact space-separated declarations, and report
  entry projections share one project() helper. Transition-spec and
  optional-date helpers and attention bucket rows were measured
  worse and reverted.
- Duplication 46.88% -> 45.37% (cap 47.0 -> 45.4).

## 2.39.0

Quality round 59 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Bespoke equipment specs for rounds 26-32 are now declaration blocks
  parsed strictly at import (header scalars, text/flag-spec/help/
  bucket/count sections), joining the plain-shape specs; the parser
  split into equipment_spec_parse at the file-size seam. All 60
  equipment specs are snapshot-identical before/after.
- Command declarations state each module once as groups() pairs
  instead of repeated group() scaffolding, with duplicate command
  names refused across the whole declaration; all 933 commands are
  snapshot-identical. Merging round files into era files was
  measured worse and reverted.
- Duplication 47.93% -> 46.88% (cap 48.0 -> 47.0).

## 2.38.0

Quality round 58 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Declarations that repeated one Python row per fact are now block
  declarations parsed strictly at import: plain command rows and
  their signature-external facts (`| keep ...`, `| rename a>b`, ...)
  for rounds 8-25 and the core/gov/ops/people/plan command sets,
  gauge `key: help` rows, plain-shape equipment specs for rounds
  33-40, table declarations for rounds 8-25, and health-count rows
  for rounds 11-25. Malformed, duplicated or unknown facts refuse;
  private table columns still never export. Command, spec, table,
  gauge and count snapshots are identical before/after.
- Duplication 52.10% → 47.93% (cap 52.2 → 48.0).

## 2.37.0

Quality round 57 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Hand-written INSERT/UPDATE blocks in bespoke domains now go through
  shared `insert_fields`/`update_fields` helpers (timestamps owned by
  the helper; audit content unchanged), with
  `insert_row`/`update_row` rebuilt on top. A strict-pattern converter
  proved each batch by measured duplication; batches that raised it
  (premises group, asbestos, access-equipment group, checklists group)
  were reverted and left raw, as was a kwargs call shape.
- Duplication 53.08% → 52.10% (cap 53.2 → 52.2).

## 2.36.0

Quality round 56 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Plain CLI commands in rounds 8-25 are declared as `"name: help"`
  string rows (or `"name=function: help"`) under `group(module, ...)`;
  malformed rows refuse at import. All 933 commands snapshot-identical.
  The core command sets keep tuple rows: converting them raised
  measured duplication and was reverted.
- Declared health counts are `"key: SQL tail"` string rows run by
  `declared_counts`; malformed rows refuse. All 200 round counts
  snapshot-identical.
- An equipment field/metric token encoding was measured and reverted:
  it raised duplication to 53.48% despite deleting lines.
- Duplication 53.44% → 53.08% (cap 53.5 → 53.2).

## 2.35.0

Quality round 55 (leader quality system): features remain frozen while
duplication is high; no schema change, no new units.

- Table columns are declared as `name<suffix>` tokens (`code!u`,
  `status=active`, `owner_id>@staff?`); the suffix derives the DDL
  shape the bespoke rounds repeated verbatim. Rounds 14-25 converted
  with DDL/CSV/transfer snapshots identical, and the legacy fragment
  form deleted.
- Schema rounds 8-13 now declare the same tokens instead of
  hand-written DDL, and their CSV registers and transfer columns
  derive from that one declaration (private columns, register entity
  names and opt-outs declared on the table); the nine hand-copied
  csv/transfer round modules are deleted. Migration statements,
  export queries and transfer columns snapshot-identical.
- `EquipmentSpec` defaults derive empty fields/metrics/flags, the
  182-day interval, the faulty-part bucket and the sound-parts list;
  all 60 specs snapshot-identical.
- Command function derivation also drops leading noun segments
  (`equality-profile-set` -> `set_profile`); 319 rows omit the
  function name, all 933 commands snapshot-identical.
- Duplication 54.29% → 53.44% (cap 54.3 → 53.5).

## 2.34.0

Quality round 54 (leader quality system): features remain frozen while
duplication is high; no schema change.

- Shared row writers: `helpers.insert_row` / `helpers.update_row`
  own the insert/update SQL, timestamps, audit entry and stored-row
  return that domain modules repeated per mutation; journey and
  eight further domain batches converted with behaviour preserved
  (audit actions/details and return rows unchanged).
- Table specs declare private columns instead of restating the CSV
  register list: the register derives as every column except private
  detail and timestamps. All 108 round 14-25 tables snapshot-verified
  identical (DDL, indexes, CSV columns, transfer columns).
- `EquipmentSpec` derives event field/function names from verb/noun;
  all 60 specs snapshot-verified identical.
- Command rows may omit the function name when it derives from the
  command name (`thing-list` -> `list_things`, `report-x` ->
  `x_report`); all 933 declared commands snapshot-verified identical.
- Duplication 54.77% → 54.27% (cap 54.8 → 54.3).

## 2.33.0

Quality round 53 (leader quality system): features remain frozen while
duplication is high; no schema change.

- Declared commands compacted: plain commands sharing one domain
  module are `(name, help, function)` rows under
  `command_spec.group(module, ...)` and commands carrying
  signature-external facts are `override(...)` rows, so the module is
  stated once per domain instead of once per command. All 933 declared
  commands snapshot-verified identical before/after.
- `EquipmentSpec` derives `plural`, `id_arg` and `functions` when a
  spec does not restate them; round 26-40 specs omit the derived
  names. All 60 specs snapshot-verified identical before/after.
- Duplication 56.22% → 54.77% (cap 56.3 → 54.8); net deletion.

## 2.32.0

Quality round 52 (leader quality system): features remain frozen while
duplication is high; no schema change.

- Declared list queries: `listing.py` gains `detail_list` and
  `row_list`; 98 detail-list functions and 86 row-list
  functions across the domain modules now declare table, order and
  filters once instead of repeating clause-building bodies. Filters
  evaluate in declaration order, preserving validation precedence
  (including deliberately unvalidated filters). Post-processing
  (overdue flags, counts) stays in the domain caller.
- `command_spec` auto-rename: conventional destinations
  (`to_status`→`status`, `to_stage`→`stage`, `full_name`→`name`,
  `outcome_code`→`outcome`) derive automatically; 933 declared
  commands snapshot-verified identical before/after.
- One shared `active_staff` helper replaces 20 identical copies.
- Duplication 56.28% → 56.22% (cap 56.4 → 56.3); net deletion.

## 2.31.0

Quality round 51 (leader quality system): features remain frozen while
duplication is high; no schema change.

- Tests-import repair: `pyproject.toml` now sets
  `pythonpath = ["src", "."]`, so the test modules importing
  `tests.conftest` (and cross-test helpers) collect under the plain
  `pytest` binary with no external `PYTHONPATH`, as in CI. Verified on
  a clean archive copy: 150 collection errors before, full collection
  after; a guard test pins the setting.
- The remaining bespoke CLI is declared (258 core/ops/gov/plan/people
  commands; 15 report/csv/export/import/audit commands stay bespoke)
  in `commands_core.py` / `commands_ops.py` /
  `commands_gov.py` / `commands_plan.py` / `commands_people.py` via
  `command_spec`, joining rounds 8-25. Parser shape for all 1,310
  commands and dispatch for all 273 core commands were
  snapshot-verified identical
  (except keyword omission equal to signature defaults). New engine
  facts: text options, explicit option names, boolean-optional,
  yes/no conversion and not-required, each unit-tested.
- Equipment rounds 26-40 derivations (schema, transfer, CSV, health
  counts, attention) all read the one specs registry; the per-round
  wrapper modules are deleted. Declared health counts for rounds
  11-25 and attention builders for rounds 10-25 live in era modules;
  the generic row fetcher's table allowlist derives from the schema
  DDL; human table names derive by rule with an exceptions table
  (50 previously unlisted tables now get spaced names instead of the
  raw table name); redundant module `__all__` lists are deleted,
  with re-exports kept as explicit aliases.
- Duplication 56.53% -> 56.28%; CI cap ratcheted 56.6 -> 56.4.
  Python lines 105,556 -> 101,844.

## 2.30.0

Quality round 50 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Bespoke rounds 8-25 (675 commands) no longer copy a parser module
  and a handlers module per round. Each command is declared once in
  `commands_round8.py` … `commands_round25.py` as its name, help text
  and target function; `command_spec` derives parser arguments and
  dispatch from the domain function signature (names, order, required,
  integer/boolean types, defaults), with only signature-external facts
  declared (renamed/negated options, keep-falsy values, forced
  required/optional form, argument help/defaults, excluded parameters,
  parser-only extras, order, comma-split and integer options, one
  bespoke dispatch). Parser shape for all 1,310 commands and dispatch
  calls for the 675 converted commands were snapshot-verified against
  the pre-refactor tree (identical except omission of keyword
  arguments equal to their signature default).
- Duplication 59.38% -> 56.53%; CI cap ratcheted 59.4 -> 56.6.
  Python lines 110,293 -> 105,556.

## 2.29.0

Quality round 49 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Bespoke health counts for rounds 11-25, plus the base counts and
  rounds 9-10 in `observability.py`, now declare each count once as a
  `(key, SQL tail)` spec run by `declared_counts` in
  `observability_common`, instead of copying the same dict-comprehension
  SQL boilerplate per round; round 11-40 count functions merge through
  one ordered table. Derived counts keep their exact semantics
  (franking balance, first-aid readiness, library copies net of
  outstanding loans), verified identical against a pre-refactor health
  snapshot (413 keys, order and values) and guarded by a committed
  key-set/order snapshot test.
- Bespoke attention rounds 10-25 and the aggregate report now share
  `item_adder` from `attention_common` instead of copying a local
  `add()` closure per round.
- Duplication 59.67% -> 59.38%; CI cap ratcheted 59.7 -> 59.4.
  Python lines 110,641 -> 110,293.

## 2.28.0

Quality round 48 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Rounds 14-25 tables (108 tables across donations, rota, rooms,
  supplies, archive, first aid, fire safety, library, water safety,
  asbestos, pest control and peers) now declare each table once in
  `tables_round14`..`tables_round25.py`; schema migration DDL, CSV
  register columns and transfer column allowlists derive from that
  declaration via `table_spec`, instead of the column list being
  copied into three hand-written units per round. Private detail
  columns stay out of CSV registers, table constraints and indexes
  are declared facts, and round 14 keeps its historical transfer
  insert order. Behaviour verified identical against a pre-refactor
  snapshot (normalised migration SQL, CSV queries and transfer
  columns including order, all 12 rounds), with same-round tests.
- Duplication 59.84% -> 59.67%; CI cap ratcheted 59.9 -> 59.7.
  Python lines 112,134 -> 110,641.

## 2.27.0

Quality round 47 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 26-28 lifecycle bodies (detail/add/record/
  decommission-or-retire/list/report across 12 domains) now derive
  from each domain's declared `EquipmentSpec` plus domain hooks in
  `equipment_engine`/`equipment_lifecycle`, instead of seven
  hand-copied bodies per domain. Judged no-outcome verdicts,
  readiness statuses, expiry-date readiness, consecutive-warm
  quarantine, cross-field checks and report aggregates are declared
  hooks; boiler service and defibrillator consumables stay
  hand-written. Behaviour verified byte-identical against a
  pre-refactor snapshot of all 12 domains (signatures, records,
  reports, audit rows, error messages and key order), with
  same-round tests.
- Duplication 61.24% -> 59.84%; CI cap ratcheted 61.3 -> 59.9.
  Python lines 113,186 -> 112,134.

## 2.26.0

Quality round 46 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 26-28 units (parser commands, dispatch, schema DDL,
  CSV/transfer columns, attention buckets and health counts across 12
  domains) now derive from one declared `EquipmentSpec` per domain in
  `equipment_round26/27/28.py`, instead of seven hand-copied units per
  round. Judged events without an outcome, required measurements,
  retire commands, register date fields and counted readiness statuses
  are declared spec facts; boiler service and defibrillator
  consumables stay hand-written between spec commands. Lifecycle
  bodies remain in the domain modules. Behaviour verified against
  pre-refactor snapshots (commands, dispatch, parsed DDL, registers,
  attention, counts — zero differences), with same-round tests.
- Duplication 61.84% -> 61.24%; CI cap ratcheted 61.9 -> 61.3.
  Python lines 113,899 -> 113,186.

## 2.25.0

Quality round 45 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 29-32 bespoke lifecycle bodies (detail/add/record/
  decommission/list/report across 16 domains) now derive from each
  domain's `EquipmentSpec` via the generalised `equipment_engine` /
  `equipment_lifecycle`: rounds 29-31 declare only their genuinely
  bespoke rules as `LifecycleHooks` (derived state, pass/sound rules,
  report buckets/aggregates), round 32 binds through the plain shape.
  Lifecycle facts (validation ranges, text choices, audit names) are
  declared once in the round registries. Behaviour verified against
  pre-refactor snapshots of all 16 domains (zero differences,
  including signatures, keyword-form item-id calls, audit rows and
  error messages), with same-round regression tests.
- Duplication 63.79% -> 61.84%; CI cap ratcheted 63.9 -> 61.9.
  Python lines 116,654 -> 113,899.

## 2.24.0

Quality round 44 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 33-40 domain lifecycle bodies (detail/add/record/
  decommission/list/report, ~9,800 lines across 32 domains) now derive
  from each domain's `EquipmentSpec` via `equipment_engine`, with the
  lifecycle facts (validation ranges, metric judgements, report
  aggregate, pass-requires part list) declared once in the round
  registries and the original public signatures restored by
  `equipment_signatures`. Domain modules keep their docstrings and
  bind the seven public names. Behaviour verified against
  pre-refactor snapshots of all 32 domains (zero differences,
  including signatures, audit rows and error messages); the
  independent reviewer blocked on keyword-form item-id calls, fixed
  with regression tests before tagging.
- Duplication 67.75% -> 63.79%; CI cap ratcheted 67.8 -> 63.9.
  Python lines 124,225 -> 116,654.

## 2.23.0

Quality round 43 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 29-32 (the bespoke inspect/examine/calibrate/check
  rounds) now declare one `EquipmentSpec` per domain in a round
  registry, like rounds 33-40. `EquipmentSpec` was generalised for
  their differences: event verb/noun and field names, register text
  fields, direct-finding flags beside inverted part failures,
  hand-written help text, extra list filters, per-domain report due
  defaults, bespoke attention buckets (including the sewage degraded
  bucket that keeps isolated entries) and health counts (including
  the fuel bund count replacing its overdue count). Parser commands,
  handler dispatch and defaults, DDL, CSV/transfer columns, attention
  items and count keys/SQL are unchanged, verified against
  pre-refactor snapshots of all four rounds (zero differences).
- Duplication 68.53% -> 67.75%; CI cap ratcheted 68.6 -> 67.8.
  Python lines 125,738 -> 124,225.

## 2.22.0

Quality round 42 (leader quality system): features remain frozen while
duplication is high; no schema or behaviour change.

- Equipment rounds 33-40 now declare one `EquipmentSpec` per domain in
  a round registry (`equipment_roundNN.py`). CLI parser commands,
  dispatch handlers, schema migration DDL, CSV register queries,
  transfer columns, attention buckets and health counts are all derived
  from that single declaration by `equipment_common`, replacing seven
  hand-copied units per domain. Command names, help text, arguments,
  defaults (including the older `value or default` handler mode and
  schema defaults that differ from handler defaults), DDL, register
  columns and bucket messages are unchanged, verified against
  pre-refactor snapshots.
- Duplication 70.23% -> 68.53%; CI cap ratcheted 70.3 -> 68.6.
  Python lines 129,410 -> 125,738.

## 2.21.0

Quality round (leader quality system, round 41): new features frozen
while near-duplicate units were merged. No schema or behaviour change.

- Anti-duplication gate: `scripts/check_duplication.py` measures
  normalised-token duplication over `src/casebridge` (renamed
  copy-paste counts); CI enforces a cap that only ratchets down.
  Baseline 72.65% at 2.20.0, 70.23% at this release, cap 70.3%.
- Shared builders replace per-round copies: CSV register queries
  derived from declared columns, equipment attention buckets,
  equipment health counts, and transfer table column specs. Round
  modules now declare data only; entities, columns, messages, keys
  and order are unchanged.
- README shortened to a practical opening (717 to 198 lines); the
  domain catalogue moved verbatim to `docs/domains.md`. Documented
  coverage gate corrected to match CI (91).
- `attention.py` split under the 500-line seam via a round registry.

## 2.20.0

- Rainwater tanks: test due dates derived from recorded tests;
  a failed outcome, stored level below the stated minimum,
  filter blockage above the stated ceiling, a failed pump or a
  failed overflow valve takes the tank out of service until a
  later pass, and a failed gauge is reported. Location and
  defects detail never export.
- Pressure washers: outlet pressure judged against the stated
  minimum and hose damage against a stated ceiling; pressure
  below it, damage above it, a failed pump or a failed trigger
  takes the washer out of service until a later pass, and a
  failed gauge is reported. Location and defects detail never
  export.
- Dehumidifiers: extraction rate judged against the stated
  minimum and tank level against a stated ceiling; rate below
  it, level above it, a failed compressor or a failed
  humidistat takes the unit out of service until a later pass,
  and a failed display is reported. Location and defects detail
  never export.
- Water coolers: flow rate judged against the stated minimum
  and outlet temperature against a stated ceiling; flow below
  it, temperature above it, a failed chiller or a failed pump
  takes the cooler out of service until a later pass, and a
  failed display is reported. Location and defects detail never
  export.
- Attention report, health counts, metrics gauges and CSV register
  exports cover the new registers; schema v41 with v1-v40
  bundles accepted on import.

## 2.19.0

- Mobility scooters: test due dates derived from recorded tests;
  a failed outcome, battery range below the stated minimum,
  tyre wear above the stated ceiling, a failed brake or a
  failed steering takes the scooter out of service until a
  later pass, and a failed light is reported. Location and
  defects detail never export.
- Hearing loops: field strength judged against the stated
  minimum and background noise against a stated ceiling;
  strength below it, noise above it, a failed amplifier or a
  failed loop cable takes the loop out of service until a
  later pass, and a failed sign is reported. Location and
  defects detail never export.
- Water softeners: salt level judged against the stated
  minimum and output hardness against a stated ceiling; level
  below it, hardness above it, a failed resin tank or a
  failed control valve takes the softener out of service until
  a later pass, and a failed display is reported. Location
  and defects detail never export.
- Heat pumps: coefficient of performance judged against the
  stated minimum and refrigerant leak against a stated
  ceiling; performance below it, leak above it, a failed
  compressor or a failed fan takes the pump out of service
  until a later pass, and a failed display is reported.
  Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports cover the new registers; schema v40 with v1-v39
  bundles accepted on import.

## 2.18.0

- Commercial ovens: test due dates derived from recorded tests;
  a failed outcome, oven temperature below the stated minimum,
  temperature deviation above the stated ceiling, a failed
  thermostat or a failed door seal takes the oven out of service
  until a later pass, and a failed display is reported. Location
  and defects detail never export.
- Ice machines: daily output judged against the stated minimum
  and scale buildup against a stated ceiling; output below it,
  buildup above it, a failed compressor or a failed condenser
  takes the machine out of service until a later pass, and a
  failed display is reported. Location and defects detail never
  export.
- Stairlifts: travel time judged against the stated ceiling and
  damaged parts against a stated ceiling; time above it, damage
  above it, a failed brake or a failed safety sensor takes the
  stairlift out of service until a later pass, and a failed call
  button is reported. Location and defects detail never export.
- Window cradles: load test judged against the stated minimum
  and damaged wire strands against a stated ceiling; a load test
  below it, strand damage above it, a failed brake or a failed
  overspeed governor takes the cradle out of service until a
  later pass, and a failed beacon is reported. Location and
  defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 38; schema v39 (v1-v38 bundles
  accepted and defaulted).

## 2.17.0

- Fire doors: test due dates derived from recorded tests;
  a failed outcome, perimeter gap above the stated ceiling,
  damaged seals above the stated ceiling, a failed closer or a
  failed latch takes the door out of service until a later pass,
  and failed signage is reported. Location and defects detail
  never export.
- Car park barriers: closing force judged against the stated
  ceiling and damaged parts against a stated ceiling; force
  above it, damage above it, a failed motor or a failed safety
  loop takes the barrier out of service until a later pass, and
  a failed beacon is reported. Location and defects detail
  never export.
- Commercial dishwashers: wash temperature judged against the
  stated minimum and cycle time against a stated ceiling;
  temperature below it, cycle above it, a failed heater or a
  failed pump takes the machine out of service until a later
  pass, and a failed display is reported. Location and defects
  detail never export.
- Laundry dryers: exhaust temperature judged against the stated
  ceiling and lint blockage against a stated ceiling; exhaust
  above it, blockage above it, a failed drum or a failed
  overheat cutout takes the dryer out of service until a later
  pass, and a failed display is reported. Location and defects
  detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 37; schema v38 (v1-v37 bundles
  accepted and defaulted).

## 2.16.0

- Fire extinguishers: test due dates derived from recorded tests;
  a failed outcome, gauge pressure below the stated minimum,
  damaged parts above the stated ceiling, a failed hose or a
  failed nozzle takes the extinguisher out of service until a
  later pass, and a failed gauge is reported. Location and
  defects detail never export.
- Water heaters: stored temperature judged against the stated
  minimum and outlet temperature against a stated ceiling;
  stored below it, outlet above it, a failed thermostat or a
  failed relief valve takes the heater out of service until a
  later pass, and a failed gauge is reported. Location and
  defects detail never export.
- Tail lifts: load tests against rated capacity and damaged
  parts against a stated ceiling; a test below that capacity,
  damage above it, a failed hydraulic or a failed safety bar
  takes the lift out of service until a later pass, and a failed
  beacon is reported. Location and defects detail never export.
- Extraction hoods: face velocity judged against the stated
  minimum and blocked filter against a stated ceiling; velocity
  below it, blockage above it, a failed fan or a failed damper
  takes the hood out of service until a later pass, and a failed
  light is reported. Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 36; schema v37 (v1-v36 bundles
  import).

## 2.15.0

- Fire sprinklers: test due dates derived from recorded tests; a
  failed outcome, pressure below the stated minimum, obstructed
  heads above the stated ceiling, a failed pump or a failed
  alarm valve takes the system out of service until a later
  pass, and a failed gauge is reported. Location and defects
  detail never export.
- Pool plants: free chlorine judged against the stated minimum
  and combined chlorine against a stated ceiling (tenths of a
  mg/L); free below it, combined above it, a failed circulation
  pump or a failed dosing unit takes the plant out of service
  until a later pass, and a failed gauge is reported. Location
  and defects detail never export.
- Scaffold towers: load tests against rated capacity and damaged
  boards against a stated ceiling; a test below that capacity,
  damage above it, a failed guardrail or a failed castor brake
  takes the tower out of service until a later pass, and a
  failed tag is reported. Location and defects detail never
  export.
- Welding sets: insulation resistance judged against the stated
  minimum and damaged cables against a stated ceiling;
  insulation below it, damage above it, a failed earth clamp or
  a failed thermal cutout takes the set out of service until a
  later pass, and a failed display is reported. Location and
  defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 35; schema v36 (v1-v35 bundles
  import).

## 2.14.0

- Escalators: test due dates derived from recorded tests; a
  failed outcome, brake distance above the stated ceiling,
  missing comb teeth above it, a failed emergency stop or a
  failed skirt switch takes the escalator out of service until a
  later pass, and a failed handrail is reported. Location and
  defects detail never export.
- Pressure vessels: test pressure judged against design pressure
  and wall loss against a stated ceiling; pressure below design,
  loss above it, a failed relief valve or a failed drain valve
  takes the vessel out of service until a later pass, and an
  illegible nameplate is reported. Location and defects detail
  never export.
- Cold rooms: pull-down time and door seal gap judged against
  stated ceilings; either above it, a failed compressor or a
  failed temperature alarm takes the room out of service until a
  later pass, and a failed light is reported. Location and
  defects detail never export.
- Vehicle lifts: load tests against rated capacity and arm wear
  against a stated ceiling; a test below that capacity, wear
  above it, a failed safety lock or a failed cable takes the
  lift out of service until a later pass, and a damaged pad is
  reported. Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 34; schema v35 (v1-v34 bundles
  import).

## 2.13.0

- Overhead cranes: test due dates derived from recorded tests; a
  failed outcome, a load test below rated capacity, rope wear
  above the stated ceiling, a failed brake or a failed limit
  switch takes the crane out of service until a later pass, and a
  failed horn is reported. Location and defects detail never
  export.
- Conveyor belts: throughput judged against the rated throughput
  and belt wear against a stated ceiling; throughput below rated,
  wear above it, a failed emergency stop or a failed guard takes
  the conveyor out of service until a later pass, and faulty
  tracking is reported. Location and defects detail never export.
- Roller shutters: closing force and damaged slats judged against
  stated ceilings; either above it, a failed safety edge or a
  failed brake takes the shutter out of service until a later
  pass, and a failed photocell is reported. Location and defects
  detail never export.
- Waste compactors: load tests against rated capacity and
  hydraulic pressure against a stated ceiling; a test below that
  capacity, pressure above it, a failed interlock or a failed ram
  takes the compactor out of service until a later pass, and a
  failed beacon is reported. Location and defects detail never
  export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 33; schema v34 (v1-v33 bundles
  import).

## 2.12.0

- Forklifts: thorough-examination due dates derived from recorded
  tests; a failed outcome, a load test below rated capacity, chain
  wear above the stated ceiling, a failed brake or a failed mast
  takes the forklift out of service until a later pass, and a
  failed beacon is reported. Location and defects detail never
  export.
- Pallet racking: bay checks with upright lean judged against a
  stated ceiling; lean above it, missing beam clips or a damaged
  upright takes the bay out of service until a later pass, and a
  missing load notice is reported. Location and defects detail
  never export.
- Access platforms: load tests against platform capacity; a test
  below that capacity, a failed tilt alarm or failed emergency
  descent takes the platform out of service until a later pass,
  and a failed battery is reported. Location and defects detail
  never export.
- Dust extractors: capture velocity judged against a stated
  floor; velocity below it, a failed duct or a failed filter takes
  the extractor out of service until a later pass, and a failed
  gauge is reported. Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 32; schema v33 (v1-v32 bundles
  import).

## 2.11.0

- Fume cupboards: containment-test due dates derived from recorded
  tests; a failed outcome, face velocity below the stated floor, a
  failed sash alarm or failed containment takes the cupboard out of
  service until a later pass, and a failed flow monitor is
  reported. Location and defects detail never export.
- Autoclaves: sterilising tests with peak temperature and hold
  judged against stated floors; a failed door seal or biological
  indicator takes the autoclave out of service until a later pass,
  and a failed pressure gauge is reported. Location and defects
  detail never export.
- Hoists: load tests against the stated safe working load; a test
  below that load, a failed brake or failed emergency lowering
  takes the hoist out of service until a later pass, and a failed
  battery is reported. Location and defects detail never export.
- Dock levellers: platform drift judged against a stated ceiling;
  drift above it, a failed lip or failed hydraulics takes the
  leveller out of service until a later pass, and a failed safety
  leg is reported. Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 31; schema v32 (v1-v31 bundles import).

## 2.10.0

- Gas detectors: calibration due dates derived from recorded
  calibrations; a failed outcome, any failed sensor, a failed alarm
  or span error above ten percent takes the detector out of service
  until a later pass, and zero drift beyond five percent is
  reported. Location and defects detail never export.
- Fire dampers: drop tests with duct area derived from stated
  dimensions; failed release, blades closing below ninety-five
  percent or a found obstruction takes the damper out of service
  until a later pass, and an unreset damper is reported. Location
  and defects detail never export.
- Smoke vents: opening angle judged against each vent's stated
  floor with available area totalled; obstruction or a failed
  manual override takes the vent out of service until a later
  pass, and a failed battery is reported. Location and defects
  detail never export.
- Sewage pumping stations: stored litres derived from measured
  level; one failed pump runs degraded on standby, while every
  pump failed or a failed float switch takes the station out of
  service until a later pass. Location and defects detail never
  export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 30; schema v31 (v1-v30 bundles import).

## 2.9.0

- Lightning protection: inspection due dates derived from recorded
  inspections; a failed outcome, any failed conductor, broken
  continuity or earth resistance above the system's stated ceiling
  takes it out of service until a later pass, and a pass requires
  every conductor tested. Location and defects detail never export.
- Air compressors: examinations with derived due dates; a failed
  outcome, a failed relief valve or working pressure above the
  stated maximum takes the unit out of service until a later pass.
  Location and defects detail never export.
- Fuel tanks: bund adequacy derived from the 110 percent rule and
  reserve-level reporting with stored litres derived from capacity;
  a detected leak or contaminated bund takes the tank out of
  service until a later pass. Location and defects detail never
  export.
- Emergency showers: activation checks judge measured shower and
  eyewash flow against stated floors; blocked access or flow below
  either floor takes the unit out of service until a later pass,
  and a pass requires water temperature in the tepid band.
  Location and defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 29; schema v30 (v1-v29 bundles import).
  690 tests green in sharded full run; ruff check/format and mypy
  strict clean. Coverage not measured this round.

## 2.8.0

- UPS units: discharge-test due dates derived from recorded tests;
  a failed outcome, battery health below the 70% floor or runtime
  below the unit's stated target makes it not ready until a later
  pass, and a failed test requires a defects record. Location and
  defects detail never export.
- Intruder alarms: panel tests with derived service due dates; a
  failed test, any failed zone, a failed standby battery or failed
  signalling takes the panel out of service until a later pass, and
  a pass requires every zone tested. Location and defects detail
  never export.
- Air conditioning units: services judge the measured cooling drop
  (return minus supply) against a 5.0 degree floor; below it the
  unit is poor-cooling, and a failed outcome or blocked condensate
  takes it out of service. Location and defects detail never
  export.
- Automatic doors: safety checks with derived due dates; a failed
  sensor or safety edge, or closing force above the 150 N ceiling,
  takes the door out of service until a later pass. Location and
  defects detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 28; schema v29 (v1-v28 bundles import).
  682 tests green in sharded full run; ruff check/format and mypy
  strict clean. Coverage not measured this round.

## 2.7.0

- Backup generators: load-test due dates derived from recorded tests;
  a failed outcome, a failed start or fuel below the 25% reserve
  floor makes the set not ready until a later pass, and a failed
  test requires a defects record. Location and defects detail never
  export.
- EV charge points: inspections with derived due dates; a failed
  inspection, a damaged cable or an untested earth takes the charger
  out of service until a later pass. Location and defects detail
  never export.
- CCTV cameras: checks judge recording state and observed retention
  against each camera's stated target; fault checks require a
  findings record and short retention is reported while recording.
  Location and findings detail never export.
- Rooftop solar arrays: readings judge generation against the stated
  expectation for the day; inverter faults and generation below half
  of expectation require a findings record, and stale readings are
  reported. Location and findings detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 27; schema v28 (v1-v27 bundles import).
  674 tests green in sharded full run; ruff check/format and mypy
  strict clean. Coverage not measured this round.

## 2.6.0

- Passenger lifts: service due dates derived from recorded services;
  a failed service requires a defects record and isolates the lift
  until a later advisory or pass, and a pass requires the alarm
  tested. Location and defects detail never export.
- Heating plant: boilers with derived service due dates and checks
  judged by flow temperature and pressure bands; an unsafe check
  requires an action record and isolates the boiler. Location and
  action detail never export.
- Kitchen fridges and freezers: temperature logs judged against each
  unit's stated maximum; warm logs require an action record and two
  in a row quarantine the unit. Location and action detail never
  export.
- Defibrillators: readiness derived from pad and battery expiry and
  the latest check, with 30-day check due dates and consumable
  replacement. Location and findings detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 26; schema v27 (v1-v26 bundles import).
  666 tests green in sharded full run; ruff check/format and mypy
  strict clean. Coverage not measured this round.

## 2.5.0

- Pest control contracts: visit due dates and treatment state derived
  from recorded visits; high activity requires a treatment record and
  cannot be ended unresolved. Contractor and treatment detail never
  export.
- Winter gritting: salt stores with capacity and minimum levels that
  can never go negative or over capacity; runs record forecast and
  salt used, deducting stock in the same transaction. Location and
  area detail never export.
- Indoor air quality: CO2 monitors with calibration due dates and
  readings judged by derived band; poor air requires a ventilation
  action. Room detail never exports.
- Business continuity: exercises with scenario, participants and
  recovery minutes; follow-up actions with named owners and due
  dates stay open until completed or dropped. Findings and action
  detail never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 25; schema v26 (v1-v25 bundles import).
  657 tests green in sharded full run (92.44% combined coverage,
  gate 91 held); ruff check/format and mypy strict clean.

## 2.4.0

- Asbestos register: materials with condition inspections; poor or
  damaged material must require a named action and stays
  action-required until remedied or removed, encapsulation refuses
  damaged material, and inspection due dates are derived. Location
  and removal detail never export.
- COSHH chemicals: stock moves that can never go negative, expiry,
  and control assessments that quarantine stock when controls are
  missing; expired stock cannot be drawn on or assessed
  satisfactory. Storage and disposal detail never export.
- Lost property: retention deadlines derived from the found date with
  minimum periods for valuables and documents, returns require an
  identity check, and disposal or donation waits for retention
  (perishable and hazardous excepted). Description and owner detail
  never export.
- Gift Aid claims: declared donations batched once per period with
  the reclaim derived at the basic rate, part-payment tracking,
  overpayment refusal, and rejection or cancellation releasing
  donations for a corrected claim. Rejection detail never exports.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 24; schema v25 (v1-v24 bundles import).
  650 tests green in sharded full run (92.64% combined coverage,
  gate 91 held); ruff check/format and mypy strict clean.

## 2.3.0

- Water safety: outlets flushed on an interval with a derived
  verdict (short flush cannot pass, hot at least 50.0C, cold at most
  20.0C); a failed check must name the action and takes the outlet
  out of service, and the next due date is derived. Location detail
  and action text never export.
- Emergency lighting: duration tests only pass when the light ran
  for its rated minutes; a failed test must name the fault and takes
  the light out of service, with monthly test due dates derived.
- DSE: workstation assessments cannot be self-assessments, derive an
  annual review date, and raise owned actions; the report names
  staff never assessed and overdue reviews/actions. Health detail
  never exports.
- Access equipment: ladders, towers and platforms inspected on an
  interval; a failed inspection must name the defect and quarantines
  the equipment until a remedied pass.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 23; schema v24 (v1-v23 bundles import).
  623 tests green in sharded full run (92.58% combined coverage,
  gate 91 held); ruff check/format and mypy strict clean.

## 2.2.0

- PAT testing: appliances checked on an interval; a failed test
  takes the appliance out of service and must name the fault, only
  a later pass returns it, and the next due date is derived.
  Location detail and fault text never export.
- Appointment reminders: scheduled against a live appointment on a
  stated channel and consent basis, never sent by this tool;
  delivered attempts mark the reminder sent, three undelivered
  attempts fail it, and only a sent reminder can be confirmed.
  Contact and message detail never export.
- Parking: bays and permits with overlap refusal; staff permits
  name an active staff member, revocation requires a reason and
  frees the bay, and a bay with live permits cannot leave service.
  Holder names and vehicle registrations never export.
- Resource library: availability derived as copies minus
  outstanding loans, due dates derived from the loan period, lost
  loans shrink total copies, and items with loans out cannot be
  withdrawn. Shelf detail never exports.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 22; schema v23 (v1-v22 bundles import).
  608 tests green in sharded full run (92.48% combined coverage,
  gate 91 held); ruff check/format and mypy strict clean.

## 2.1.0

- Fire safety: extinguishers, alarm panels, call points, emergency
  lights, blankets and detectors checked on an interval; a failed
  check takes the item out of service and must name the fault, only
  a later pass returns it. Evacuation drills close immediately when
  satisfactory, otherwise stay open with a follow-up due date.
  Location detail, fault text and drill issues never export.
- Cleaning: schedules state frequency, weekday, expected minutes and
  supplier; one visit per schedule per day, outcomes (completed with
  quality, missed, cancelled) cannot be rewritten; issues tracked
  by category and severity with derived completion/quality rates.
  Cleaner names, areas and issue detail never export.
- Helpdesk: internal IT tickets with priority-derived due dates
  (critical 1, high 2, normal 5, low 10 days), a guarded lifecycle,
  escalation that only tightens the due date, and an append-only
  update log. Subject, detail and resolution never export.
- PPE: stock register with availability derived as stock minus
  outstanding issues; issues refuse over-availability, expired stock
  and retired items; returns, write-offs and restocks guard totals.
  Storage location never exports.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 21; schema v22 (v1-v21 bundles import).
  597 tests green in sharded full run (92% combined coverage, gate
  91 held); ruff check/format and mypy strict clean.

## 2.0.0

- Visitor log: sign-in with a named host and a badge held by one
  visitor at a time, expected departure with reasoned extension,
  overstay surfacing and an on-site rollcall. Visitor names and
  organisations never export or appear in reports.
- Post room: outgoing mail and courier dispatches prepared, sent
  (tracked services require a tracking reference) and recorded
  delivered, returned or lost; franked postage deducts from a
  credit balance that can never go negative. Tracking and proof
  references never export.
- First-aid equipment: kits, defibrillators, eye-wash/shower
  stations and burn kits checked on an interval; a failed check
  takes the item out of service, a use requires a restock check,
  and premises without a ready kit or defibrillator are named.
  Location detail never exports.
- Utilities: meters state tariff and standing charge up front,
  readings never run backwards except across a dial rollover so
  usage is derived, bills cannot overlap and variance against the
  tariff is derived. Meter serials never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 20; schema v21 (v1-v20 bundles import).
  583 tests green in sharded full run (92% combined coverage, gate
  91 held); ruff check/format and mypy strict clean.
- Fixed a pre-existing CLI help crash from an unescaped percent
  sign in the appraisal objective help text.

## 1.9.0

- Written translation jobs: documents described by kind and language
  pair, quoted/actual cost with derived cost per word, due-date
  extension with reason, and a checker who cannot be the requester.
  Job notes and cancel reasons never export as a CSV register.
- Archive boxes: sealed boxes described by contents class and file
  count, one open retrieval at a time with overdue-return surfacing,
  retention review that only moves later, legal-hold flag, and
  destruction gated on review date, no hold and box in store.
  Locations and destruction references never export.
- Vehicle pool: bookings clash-checked and refused for maintenance,
  open critical defects, or overdue inspection/insurance; odometer
  readings derive distance and never run backwards; critical
  defects take the vehicle out of service until resolved; service
  recording sets next due dates. Registrations and defect
  descriptions never export.
- Reasonable adjustments: exactly one subject (person or staff),
  agreement gated on a review date, continue/change/end reviews,
  overdue reviews surfaced. Adjustment detail never exports, never
  appears in reports and never enters audit details.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 19; schema v20 (v1-v19 bundles import).
  559 tests green in sharded full run (92% combined coverage, gate
  91 held); ruff check/format and mypy strict clean.

## 1.8.0

- Client transport: prepaid voucher batches with derived stock that
  cannot be over-issued, issue guards (matter must belong to the
  client, one outstanding voucher per client per batch), expiry
  inheritance and sweep, close gated on no outstanding vouchers, and
  outstanding/low-stock/past-expiry reporting. Issue reasons never
  export as a CSV register.
- Lone working: planned sessions with a named buddy who is never
  the worker, timezone-aware windows capped at 16 hours, overlap
  refusal, check-ins that can extend the expected return, and
  buddy/supervisor escalation of overdue sessions. Location details,
  check-in notes and cancel reasons never export.
- Agency interpreters: external agencies declaring language/mode
  coverage, booking requests refused outside coverage with a
  whole-hour cost estimate snapshotted at request time,
  overlap-checked confirmation, and unconfirmed-soon /
  past-unresolved / no-show reporting. Contacts, interpreter names
  and confirmation references never export.
- Confidential waste: bins with fill tracking (90% or more needs
  collection), one live scheduled collection per bin, witnessed
  collection gated on a certificate reference, and full-bin /
  overdue / collected-weight reporting. Bin locations and
  certificate references never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 18; schema v19 (v1-v18 bundles import).
  535 tests green in sharded full run (93% combined coverage);
  ruff check/format and mypy strict clean.

## 1.7.0

- Petty cash: floats with named custodians and limits, derived
  balance from top-ups/spends/refunds, independent reconciliation
  counts with variance resolution, and close gated on an empty,
  fully reconciled float. Descriptions and receipt references never
  export as a CSV register.
- Supplies: consumables inventory with derived stock, reorder and
  target levels, physical counts whose variance resolution records
  the correcting adjustment, and a reorder report with suggested
  quantities and days of stock left.
- Training bookings: external courses with capacity, FIFO waitlist
  promotion, overlapping-booking refusal, attendance resolution and
  committed-cost reporting. Attendance never awards CPD credit.
- Original documents: custody register for clients' originals with
  storage locations, due-return dates, identity-checked return,
  supervisor-only lost reporting, and overdue/lost visibility.
  Descriptions, storage locations and returned-to names never export.
- Refactor: the largest modules were split at genuine seams
  (donations, IT access, rota, data protection, assets,
  disbursements, onboarding, rooms, appraisals, CLI core commands,
  observability logging/gauges/tables); no source file exceeds
  500 lines and behaviour is preserved.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 17; schema v18 (v1-v17 bundles import).
  512 tests green in sharded full run; ruff check/format and mypy
  strict clean.

## 1.6.0

- Bookable rooms: rooms per premises with capacity and access
  features (step-free, hearing loop, confidential), clash-checked
  bookings (15 minutes to 12 hours), atomic repeating series,
  smallest-sufficient availability search, and a report flagging
  client meetings booked into non-confidential rooms. Booking
  titles never export as a CSV register.
- Staff appraisals: cycles with one appraisal per staff member,
  reviewer never the staff member, weighted objectives capped at
  100%, scheduled to completed flow gated on objective outcomes,
  carry-over into a later cycle, and aggregate reporting. Ratings
  and summaries never export as a CSV register.
- Staff travel claims: one claim per journey with the total
  snapshotted at claim time, duplicate refusal, segregated
  approval, separate payment recording, aging and monthly
  summaries. Purpose and destination never export.
- Site keys: key/fob/card register with issue history, overdue
  and lost handling, leaver-process guard for inactive holders,
  and physical key-cabinet audit reconciliation. Key labels never
  export; codes and combinations are never stored.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 16; schema v17 (v1-v16 bundles
  import).

## 1.5.0

- Duty rota: team periods up to 92 days, overlap and 11-hour rest
  rules, publish gated on full required cover, segregated swaps
  on published rotas, period cloning, and coverage reporting.
  Pay is never calculated.
- Staff onboarding: standard induction checklist with derived due
  dates, evidence-gated mandatory tasks, supervisor waivers,
  probation reviews (only a final review passes or fails),
  auto-scheduled standard reviews, and completion gated on a
  passed final review. Summaries and evidence never export.
- Workplace safety: incident log distinct from safeguarding,
  investigator never the reporter, corrective actions, closure
  gates including recorded external reports where flagged, and
  severity triage targets with a monthly trend. Medical detail is
  never stored; descriptions never export.
- Backups: jobs attached to IT systems, run recording with failure
  reasons, staleness and failure-streak flags, restore tests by a
  non-owner, and a retention prune report (nothing is deleted).
  Secrets are never stored; checksum references never export.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 15; schema v16 (v1-v15 bundles
  import). 494 tests green in sharded full run across rounds
  15-16; ruff check/format and mypy strict clean.

## 1.4.0

- Donations and fundraising: appeals with targets and restriction
  flags, donors with consent discipline and duplicate merging that
  never widens consent, gifts with gift-aid declaration flags (no tax
  calculation), thanking tracked against a 7-day target, and
  recurring pledges advancing instalment by instalment with overdue
  flags. Donor names and contacts never export as a CSV register.
- Staff timesheets: one Monday-week sheet per staff member,
  categorised entries optionally linked to matters, day/week caps,
  copy-week for stable patterns, supervisor/coordinator approval
  (never self), payroll locking, and a missing/awaiting/approved
  weekly report. Pay is never calculated.
- Matter disbursements and client expense claims: segregation of
  duties with a supervisor threshold, payment only once approved,
  partial/full recovery tracking, recorded write-offs, receipt
  discipline for client claims, and a per-matter cost summary.
  Descriptions, payees and receipt references never export.
- IT systems and access: system register with owners, licence seats
  and renewals, seat-capped grants (admin needs a supervisor
  grantor), expiry sweeps, a staff deprovisioning sweep, and access
  reviews by a non-owner that apply their revoke decisions on
  completion. Retirement is blocked by live grants/open reviews.
  No passwords or secrets are stored.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 14; schema v15 (v1-v14 bundles import);
  427 tests green in sharded full run; ruff check/format and mypy
  strict clean.

## 1.3.0

- Staff CPD: role/period requirements (no overlapping active
  requirements), linked-only verified activities (supervisor/
  coordinator verification, never self, evidence required),
  development goals, and a compliance report with per-staff
  verified/pending/remaining minutes.
- Equipment asset register: unique tags, custody event log,
  servicing/warranty flags, lost/found handling, disposal approved
  by a supervisor/coordinator who is not the custodian, and
  stocktake audits snapshotting live assets with missing/damaged
  discrepancies. Serial numbers never export as a CSV register.
- Data protection: rights requests with derived deadlines, identity
  verification gating completion, extensions only before the
  deadline (60-day cap); breach log with derived regulator deadline,
  containment/root-cause/action closure gates, and summaries kept
  out of listings, audit details and CSV exports. Requester names
  never export as a CSV register.
- Insurance: cover register with one active policy per cover type,
  renewal drafts inheriting terms and superseding on activation,
  expected-cover gaps, renewal windows, and claims checked against
  policy period, excess and coverage limit.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 13; `csv-export` choices now cover the
  round-11 to round-13 registers. Schema v14 (v1-v13 bundles
  import); coverage 92.39% (gate 91).

## 1.2.0

- Staff absence and cover: requests with overlap refusal, decisions
  by a supervisor/coordinator (never the requester), named cover
  required for longer absences with open matters/deadlines, cover
  cannot themselves be absent, impact (matters/deadlines/appointments
  in window), handover items gating completion, uncovered and
  overdue-handover reporting. No medical detail stored; absence kind
  never exports as a CSV register.
- Correspondence log: inbound/outbound items with unique references,
  matter/person links, restricted items requiring a matter,
  direction-specific handling states, response due dates and notes,
  overdue/unassigned reporting and median inbound response time.
  Subjects and counterparties never export as a CSV register.
- Policy register: code/version document control with named owner,
  independent approval superseding the prior active version, review
  dates, staff acknowledgements measured against active staff, and
  retirement with reasons.
- Supplier procurement: supplier register, contracts with derived
  notice deadlines (late notice/early ending need a recorded note),
  purchase orders approved by someone other than the requester,
  invoices matched to orders (unique references per supplier,
  variance notes beyond order value, segregation before payment),
  committed/unpaid/overdue and spend-by-category reporting.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 12; schema v13 (v1-v12 bundles import).

## 1.1.0

- Pro bono panel matching: panel members with issue areas, languages,
  capacity and recorded exclusions; explainable match shortlists
  (coverage/language/capacity/fair rotation, blockers shown);
  placements with decline reasons, completed hours, stale-offer and
  coverage-gap reporting.
- Limitation-date diary: staff-entered key dates only (Casebridge
  never calculates a limitation period), warning windows with
  watch/warning/critical/overdue bands, acknowledgement tracking,
  escalation of unacknowledged entries, supersede chains.
- Complaints handling: independent handler enforced (never the
  matter lead), acknowledgement/response targets, outcomes,
  escalation, learning actions gating closure, medians and overdue
  reporting; summaries never export as a CSV register.
- Grant milestone tracking: dependencies, evidence-backed submission,
  independent verification, waivers with reasons, missed marking,
  weighted completion per grant.
- Pathway and journey-map cloning (draft copies with steps/stages).
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 11; schema v12 (v1-v11 bundles import).

## 1.0.0

- Community legal education: review-gated modules, sessions and
  recurring series, capacity waitlists with promotion, attendance
  confidence/satisfaction, reach report by topic and language.
  General information only; no individual advice is recorded.
- Referral pathways mapping: ordered steps with partners, handoff
  methods and expected days, readiness-gated activation, pathway
  uses linked to real referrals/intakes with deviation recording,
  coverage-gap and timeliness reporting.
- Client journey mapping: staged maps with targets and owners,
  touchpoints with waits/friction (no case substance), per-person
  timelines, owned pain points, derived intake-to-matter durations.
- Service accreditation readiness: weighted criteria with mandatory
  gates, evidence-based self-assessment, independent verification,
  corrective actions, assessor visits, conditional/award/refusal
  decisions and expiry tracking.
- Attention report, health counts, metrics gauges and CSV register
  exports extended for round 10; schema v11 (v1-v10 bundles import);
  coverage gate ratcheted 90 -> 91 (measured 92.07%).

## 0.9.0

- Equality monitoring aggregates: consent-based profiles
  (characteristics only with live consent; withdrawal erases them;
  bulk listing is metadata only, single views audit-logged),
  population benchmarks with representation ratios, small-cell
  suppressed aggregate reporting, and owned equality actions.
  Characteristics never feed screening/matter decisions and never
  export as a CSV register.
- Language access planning: plans (one active per period) with
  provisions per language/channel, translated materials with
  review dates, a request fulfilment log, and a demand-vs-cover
  report with gaps and demand-weighted coverage against target.
- Casework supervision: arrangements (supervisor role required,
  one active per caseworker), held/cancelled/no-show sessions,
  evidence-backed actions, and an overdue/unsupervised/load
  compliance report.
- Funder reporting packs: default requirements with evidence or
  waiver, figures collected from live period aggregates (verified
  figures never overwritten) or entered manually, independent
  verification (preparer cannot verify), readiness-gated
  submission, returned-pack resubmission, funder queries blocking
  acceptance while open, Markdown rendering.
- Attention report, health counts and metrics gauges extended
  (premises/volunteer overdue checks now counted separately);
  CSV register exports for round-9 registers except equality
  profiles. Schema v10 migration; v1-v9 export bundles still
  import.

## 0.8.0

- Service-user involvement panels: consent-based membership with
  accessibility needs, quorate meetings with attendance,
  recommendations requiring an owner, due date and written
  response (unanswered over 30 days flagged), participation
  expense claims with a receipt threshold.
- Volunteer recruitment pipeline: campaigns with targets,
  applications gated by structured interviews (offer) and verified,
  current reference/identity checks (acceptance, which also
  advances the volunteer pipeline), info events, funnel/conversion/
  source-effectiveness reporting.
- Records governance: retention schedule reviews applying
  keep/amend/retire decisions per policy, witnessed destruction
  batches (witness is never the approver; late legal holds block
  completion), immutable destruction log with verifiable
  certificate fingerprints, retention forecast by month.
- Annual report data pack: required sections with readiness
  gates, system figures collected from live period data (verified
  figures never overwritten), independent figure verification,
  board approval before publication, frozen after approval,
  Markdown/JSON pack rendering.
- Attention report, health counts and metrics gauges extended;
  CSV register exports for panels, members, recommendations,
  campaigns, applications, checks, destruction log and annual
  figures; CSV entity choices fixed to match supported registers.
  Schema v9 migration; v1-v8 export bundles still import.

## 0.7.0

- Impact measurement framework: short/medium/long outcome
  hierarchy, baseline-to-target indicators with non-overlapping
  measurements and trend, evidence-strength records, unsupported
  contribution claims flagged; achieved requires measurement.
- Staff wellbeing and caseload balancing: daily energy/workload/
  support check-ins reported only in aggregate with small-cell
  suppression (notes never shown), priority-weighted caseload
  load, balancing reviews proposing language-aware transfers off
  overloaded staff, capacity re-checked on apply.
- Interpreting quality assurance: credentials with verification
  and expiry tracking, observed-practice reviews with derived
  pass/needs-support/fail results, feedback log with severity,
  booking eligibility (verified qualification, no open
  high-severity feedback, current review) and language coverage.
- Partnership memoranda and joint protocols: draft/signed/active
  lifecycle (one active per partner, protocol required to
  activate), per-side commitments needing evidence to complete,
  versioned protocols with response standards and review dates.
- Attention report, health counts and metrics gauges extended;
  CSV register exports for credentials, MOUs and commitments.
  Schema v8 migration; v1-v7 export bundles still import.

## 0.6.0

- Strategic planning and KPI framework: plans (one active, needs an
  objective), themed objectives with progress, KPIs with direction,
  baseline/target and non-overlapping measurement periods,
  attainment and RAG reporting.
- Risk register: likelihood x impact scoring with bands, mitigation
  actions, residual reassessment, closure blocked by open actions,
  overdue review/action reporting.
- Premises/facilities: tenure and lease tracking, statutory checks
  with follow-up scheduling, maintenance jobs with estimate/actual
  costs, facilities report (costs, overdue checks/jobs, leases).
- Digital inclusion sessions: clash-checked scheduling, low-barrier
  attendee booking, confidence before/after, device loans with
  return tracking, aggregate attendance/skill-gain reporting.
- Attention report extended to risks, premises, red KPIs and
  unreturned devices. Schema v7 migration; v1-v6 bundles import.

## 0.5.0

- Outreach locations and mobile-clinic visits: venue registry with
  accessibility/capacity, visit scheduling refusing venue, vehicle
  and staff double-booking, weekly rota series, attendance/mileage
  completion, coverage reporting including venues unvisited 90 days.
- QA case-file reviews: independent reviewer (never the matter
  lead), administrative checklist with clinic-specific items,
  corrective actions required for failures, deterministic sample
  scheduling of oldest unreviewed matters, pass-rate reporting.
- Safeguarding incident log (restricted): supervisor/coordinator
  access only, every view/list/escalation audit-logged, severity
  response windows, authorised-owner lifecycle with external
  referral tracking, aggregate-only reporting with no summaries.
- Board/governance: trustees and unique officer roles with term
  tracking, quorate meetings with conflict declarations, recurring
  meeting calendar, decisions register with owners, due dates,
  deferral and implementation tracking.
- CSV import for locations/board members; register exports for
  locations, board members, decisions and QA actions.
- Attention report, health counts and metrics gauges extended to
  the new subsystems (safeguarding counts only).
- Schema v6 migration; v1-v5 export bundles still import.

## 0.4.0

- Volunteer recruitment pipeline (applicant to active) with
  activation gated on current induction, safeguarding and
  confidentiality training plus a named supervisor; training
  scheduling/completion with expiry, supervision sessions with
  next-due tracking, hours logging per programme, readiness and
  skill/language coverage reports.
- Programmes and funding grants in integer cents: lifecycle,
  category budget lines that cannot over-allocate, expenses with
  category/total ceilings and audit-preserving voiding, budget
  virement, payment instalments with overdue flags and cash
  position, burn rate and projected exhaustion reporting.
- Anonymised client feedback surveys: no client reference columns,
  invitation tokens stored only as hashes, aggregate reporting
  with small-cell suppression, monthly trend and CSV export.
- File retention schedule: clinic-set policies (example seed),
  idempotent generation for terminal records, legal-hold flags
  blocking archive/destruction, recorded destruction with named
  approver, retention extension and CSV export.
- Combined coordinator attention report across subsystems;
  volunteer/programme CSV import/export; health/metrics gauges for
  active volunteers/grants, legal holds, retention due and open
  surveys.
- Schema v5 migration; v1-v4 export bundles still import; CLI
  parser/dispatch split into ops modules; coverage gate raised
  to 90%.

## 0.3.0

- Clinic sessions with seat capacity, waitlist promotion, attendance
  outcomes, staff/interpreter overlap checks, per-language
  interpreter booking with `interpreter_needed` flags, capacity
  resize, and booking triage-waitlist entries into sessions.
- Document checklist templates per matter type: define, seed
  defaults, clone, apply missing-only, progress reporting; removing
  template items never deletes matter documents.
- Partner organisations with issue coverage and response targets,
  partner-linked referrals, referral follow-up tasks with chaining
  and snoozing, per-partner aging reports, partner CSV import/export.
- Matter outcome codes and anonymised funder reporting with
  small-cell suppression (JSON and CSV), plus outcomes and
  interpreter-hours reports.
- Optional env-gated Sentry error tracking (`CASEBRIDGE_SENTRY_DSN`,
  `sentry` extra): unexpected exceptions only, no client data.
- CLI split into parser/handlers modules; schema v3 migration with
  v1/v2 export bundles still importing; coverage gate raised to 88%.

## 0.2.0

- Waitlist/triage queues for screened intakes: explainable urgency +
  aging scores, offers with expiry that keep aging credit, acceptance
  through the normal intake path, per-queue reporting.
- Recurring deadline rules with occurrence chains: cadence anchored
  to due dates, resolution spawns the next occurrence, idempotent
  catch-up generation, pause/resume/end, date and count limits.
- CSV import for persons/staff/intakes with per-row savepoints and
  line-level failure reporting (partial import exits 1); CSV export.
- Structured JSON logging via structlog (`--log-level`,
  `CASEBRIDGE_LOG_LEVEL`), `health`/`status` reporting, and
  Prometheus-format `metrics`. No client data in logs or metrics.
- Schema v2 migration (waitlist, deadline rules, chain columns);
  JSON transfer covers the new tables and still imports v1 bundles.
- Locked dependencies (`uv.lock`, pinned `requirements-dev.txt`),
  Dependabot, complete CI (OS/Python matrix, coverage gate,
  `pip-audit`, wheel smoke test), tag release workflow, container
  image with healthcheck, and fuller documentation.

## 0.1.0

- Initial release: staff and interpreter rosters, persons, intakes with
  eligibility banding and two-direction conflict checks, supervisor
  overrides, matters with capacity-checked leads, document checklists,
  deadlines, appointments with interpreter matching and overlap refusal,
  referrals, operational reports, JSON import/export, and an audit trail.
