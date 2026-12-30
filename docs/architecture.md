# Architecture

## Layers

- `validation.py` — pure value checks and name normalisation. No I/O.
- `store.py` — SQLite connection, append-only migrations, the single
  transaction boundary (`BEGIN IMMEDIATE`; nested calls join the outer
  transaction), and `0600` database creation.
- `equipment_spec.py` / `equipment_spec_parse.py` /
  `equipment_common.py` /
  `equipment_engine.py` / `equipment_lifecycle.py` /
  `equipment_hooks.py` / `equipment_signatures.py` — equipment
  rounds 26-40 declare one `EquipmentSpec` per domain as a
  declaration block parsed strictly at import, in the specs
  registry (`equipment_specs.py`, with domain modules bound in
  `equipment_registry.py`); parser commands, dispatch,
  schema DDL, CSV/transfer columns, attention buckets and health
  counts derive from it in `equipment_common`. The domain lifecycle
  bodies (detail/add/record/decommission-or-retire/list/report) also
  derive from it in `equipment_engine`/`equipment_lifecycle`, with
  the original public signatures restored by
  `equipment_signatures`. The plain test shape (rounds 32-40) needs
  only spec facts; the bespoke rounds 26-31 also declare
  `LifecycleHooks` (derived state, judged verdicts, pass/sound
  rules, report buckets) in their domain modules, which keep their
  docstrings, genuinely domain-specific constants and extra
  hand-written commands (boiler service, defibrillator consumables),
  and bind the seven public names.
- `table_spec.py` — bespoke rounds 8-25 declare each table once in
  `schema_vNN_*.py`/`tables_vNN_*.py` (column tokens, indexes,
  constraints and private register columns); schema migration DDL,
  CSV register queries and transfer column allowlists derive from
  that declaration, so the column list is never copied between the
  three units. Private detail columns stay out of the CSV register.
- `intakes.py` — staff, interpreters, persons, intakes, eligibility
  banding, conflict checks, acceptance with supervisor overrides.
- `matters.py` — matters, capacity-checked assignment, checklists,
  deadlines, closure rules.
- `scheduling.py` — appointments (overlap and interpreter rules) and
  referrals (state machine, intake status side effect).
- `waitlist.py` — triage queues: explainable urgency+aging scores,
  offers with expiry, acceptance through the intake path.
- `recurrence.py` — recurring deadline rules and occurrence chains;
  idempotent catch-up generation, cadence anchored to due dates.
- `checklists.py` — document checklist templates per issue area;
  applying adds missing documents only and never deletes matter rows.
- `sessions.py` + `session_rules.py` — clinic sessions with seat
  capacity, waitlist promotion, attendance, and the overlap/language
  rules that keep staff, interpreters and clients single-booked.
- `partners.py` — partner roster, referral follow-up tasks, and
  per-partner aging against response targets.
- `reports.py` — SQL aggregation, including the anonymised funder
  report with small-cell suppression (no names or ids).
- `volunteers.py` — recruitment pipeline with training-gated
  activation, supervision sessions, hours logging and readiness
  reporting.
- `funding.py` — programmes and grants in integer cents; budget
  lines and expenses enforce category and total ceilings; burn
  rate and projected exhaustion reporting.
- `feedback.py` — anonymised surveys: no client reference columns,
  invitation tokens stored as hashes, aggregate reporting with
  small-cell suppression.
- `retention.py` — retention policies and schedule generation for
  terminal records; legal-hold flags block archive/destruction;
  destruction is a recorded event, never a delete.
- `outreach.py` — outreach venues and mobile-clinic visits/rotas;
  venue, vehicle and staff double-booking refused.
- `qa.py` — independent case-file reviews against an administrative
  checklist, corrective actions, deterministic sample scheduling.
- `safeguarding.py` — restricted incident log: supervisor/coordinator
  access only, views audit-logged, aggregate reporting counts only.
- `governance.py` — board members, quorate meetings with conflict
  declarations, decisions register with implementation tracking.
- `strategy.py` / `risks.py` / `premises.py` / `digital.py` —
  strategic plans and KPIs, risk register with residual scoring,
  premises checks and maintenance, digital inclusion sessions.
- `impact.py` — theory-of-change outcomes, baseline-to-target
  indicators, non-overlapping measurements, evidence strength.
- `wellbeing.py` — staff check-ins (aggregate, small-cell
  suppressed) and caseload balancing reviews with
  capacity-checked, language-aware transfer proposals.
- `interpreter_qa.py` — credentials, observed-practice reviews
  with derived results, feedback, booking eligibility.
- `partnerships.py` — memoranda of understanding, per-side
  commitments, versioned joint-working protocols.
- `involvement.py` + `involvement_actions.py` — service-user panels:
  consent-based membership, quorate meetings, recommendations with
  owner/due/response discipline, participation expenses.
- `recruitment.py` + `recruitment_checks.py` — campaigns and
  applications gated by structured interviews and verified
  reference/identity checks; acceptance advances the volunteer
  pipeline; funnel/source reporting.
- `records_schedule.py` + `records_log.py` — retention schedule
  reviews applying keep/amend/retire decisions, witnessed
  destruction batches, immutable destruction log with certificate
  fingerprints, retention forecast.
- `annual_report.py` + `annual_pack.py` — annual report sections
  and figures with readiness/verification/board-approval gates,
  system figure collection from live period data, Markdown/JSON
  data pack rendering.
- `equality.py` — consent-based equality profiles (withdrawal
  erases characteristics), population benchmarks, suppressed
  aggregate reporting, equality actions.
- `language_access.py` + `language_materials.py` — language access
  plans and provisions, translated materials with review dates,
  request fulfilment log, demand-vs-cover report.
- `supervision.py` — casework supervision arrangements, sessions,
  actions, overdue/unsupervised compliance report.
- `funder_packs.py` + `funder_figures.py` — funder reporting packs:
  requirements with evidence, collected/manual figures with
  independent verification, queries, readiness-gated submission.
- `cpd.py` — role CPD requirements, verified activities (linked
  only, never self-verified), development goals, compliance report.
- `assets.py` — equipment register with custody events, servicing,
  approved disposal, and stocktake audits with discrepancies.
- `data_protection.py` — rights requests (identity gate, extension
  discipline) and breach handling (regulator deadline, closure
  gates, summaries restricted from listings/exports).
- `insurance.py` — cover register (one active policy per cover
  type, renewal supersede), claims against period/excess/coverage.
- `donations.py` — appeals, donors (merge without widening consent),
  gifts with restriction/gift-aid flags, pledges, thanking, report.
- `timesheets.py` — Monday-week sheets, categorised entries, copy-week,
  supervisor approval, payroll locking, missing/awaiting report.
- `disbursements.py` — matter costs with segregation, supervisor
  threshold, payment, recovery and write-off; client expense claims;
  per-matter cost summary.
- `it_access.py` — systems, licence seats/renewals, seat-capped grants,
  expiry, deprovisioning sweep, access reviews applying revocations.
- `rota.py` — duty periods (publish needs full cover), overlap/rest
  checked shifts, supervisor-approved swaps, coverage report.
- `onboarding.py` — template induction tasks, evidence/waiver
  discipline, probation reviews and extension, completion gates.
- `safety.py` — workplace incidents/near misses, independent
  investigation, corrective actions, external-report flag gate.
- `backups.py` — backup jobs per IT system, runs, derived staleness,
  restore tests (tester is not owner), uncovered-system report.
- `rooms.py` — bookable rooms per premises, clash/capacity-checked
  bookings, atomic series, availability, confidentiality flags.
- `appraisals.py` — appraisal cycles, independent reviewers,
  weighted objectives, carry-over, completion reporting.
- `travel.py` — staff travel/mileage claims, duplicate guard,
  segregated approval, payment aging, monthly summaries.
- `site_keys.py` — physical key/fob/card register, issue history,
  lost-key visibility, cabinet-count reconciliation.
- `translation_jobs.py` / `archive_boxes.py` / `vehicle_pool.py` /
  `access_adjustments.py` — written translation with independent
  check, archive retrieval and gated destruction, vehicle bookings
  with defect gating, reasonable adjustments with reviews.
- `visitor_log.py` / `post_room.py` / `first_aid.py` /
  `utilities.py` — visitor sign-in with badge rollcall, mail and
  courier dispatches with a franking balance that cannot go
  negative, first-aid equipment checks with restock gating, and
  utility meters with monotonic readings and derived bill
  variance.
- `fire_safety.py` / `cleaning.py` / `helpdesk.py` / `ppe.py` —
  fire equipment checks with out-of-service gating and drills with
  follow-up closure, cleaning schedules/visits with derived
  completion and quality rates, helpdesk tickets with
  priority-derived SLA due dates and append-only updates, and PPE
  stock whose availability is derived from issues and returns.
- `pat_testing.py` / `reminders.py` / `parking.py` / `library.py` —
  appliance tests with out-of-service gating and derived due dates,
  appointment reminder attempts with a three-attempt failure rule,
  parking permits with overlap refusal, and library loans whose
  availability and due dates are always derived.
- `water_safety.py` / `emergency_lighting.py` / `dse.py` /
  `access_equipment.py` — water flushing and temperature checks with
  derived verdicts, emergency light duration tests derived from the
  rated minutes, workstation assessments with owned actions, and
  access equipment inspections with quarantine on failure.
- `asbestos.py` / `coshh.py` / `lost_property.py` / `gift_aid.py` —
  asbestos condition inspections that cannot leave damaged material
  silent, chemical stock/expiry with quarantine on missing controls,
  lost property held for a derived retention deadline, and Gift Aid
  claims batching declared donations once with derived reclaim.
- `pest_control.py` / `gritting.py` / `air_quality.py` /
  `continuity.py` — pest contracts whose visit due dates and
  treatment state derive from recorded visits, salt stores that
  gritting runs draw down without going negative, CO2 readings
  judged by derived band, and continuity exercises with owned,
  dated follow-up actions.
- `lifts.py` / `heating.py` / `kitchen_fridges.py` /
  `defibrillators.py` — lifts isolated by failed services, boilers
  judged by flow temperature and pressure bands, fridge logs judged
  against each unit's stated maximum with quarantine on repeated
  warm logs, and defibrillator readiness derived from consumable
  expiry and the latest check.
- `generators.py` / `ev_chargers.py` / `cctv_cameras.py` /
  `solar_arrays.py` — generator readiness derived from load tests,
  fuel reserve and start state, chargers taken out of service by
  failed inspections, CCTV retention judged against each camera's
  stated target, and solar generation judged against the stated
  expectation for the day.
- `ups_units.py` / `intruder_alarms.py` / `aircon_units.py` /
  `automatic_doors.py` — UPS readiness derived from discharge tests,
  battery health floor and stated runtime target, alarm panels taken
  out of service by failed zones, battery or signalling, aircon
  cooling drop judged against a stated floor, and automatic doors
  isolated by failed sensors, safety edge or closing force above
  the ceiling.
- `lightning_protection.py` / `air_compressors.py` / `fuel_tanks.py` /
  `emergency_showers.py` — lightning systems isolated by failed
  conductors, broken continuity or earth resistance above the
  stated ceiling, compressors isolated by a failed relief valve or
  working pressure above the stated maximum, fuel tank bund
  adequacy derived from the 110 percent rule with leak isolation,
  and emergency shower flow judged against stated floors with
  blocked-access isolation.
- `gas_detectors.py` / `fire_dampers.py` / `smoke_vents.py` /
  `sewage_pumps.py` — gas detectors isolated by failed sensors,
  a failed alarm or span error above ten percent with zero drift
  reported, fire dampers isolated by failed release, incomplete
  blade closure or obstruction, smoke vents judged by opening
  angle against a stated floor, and sewage pumping stations
  degraded on standby with isolation when every pump or the float
  switch fails.
- `fume_cupboards.py` / `autoclaves.py` / `hoists.py` /
  `dock_levellers.py` — fume cupboards isolated by face velocity
  below a stated floor, a failed sash alarm or failed containment
  with flow-monitor failure reported, autoclaves isolated by
  temperature or hold below stated floors, a failed door seal or
  biological indicator, hoists isolated below the safe working
  load or by a failed brake or emergency lowering, and dock
  levellers isolated by platform drift above a stated ceiling or
  failed lip or hydraulics.
- `forklifts.py` / `pallet_racking.py` / `access_platforms.py` /
  `dust_extractors.py` — forklifts isolated by a load test below
  rated capacity, chain wear above a stated ceiling or a failed
  brake or mast with beacon failure reported, racking bays
  isolated by upright lean above a stated ceiling, missing beam
  clips or a damaged upright, access platforms isolated below
  platform capacity or by a failed tilt alarm or emergency
  descent, and dust extractors isolated by capture velocity below
  a stated floor or a failed duct or filter.
- `overhead_cranes.py` / `conveyor_belts.py` / `roller_shutters.py` /
  `waste_compactors.py` — cranes isolated by a load test below
  rated capacity, rope wear above a stated ceiling or a failed
  brake or limit switch with horn failure reported, conveyors
  isolated by throughput below the rated throughput, belt wear
  above a stated ceiling or a failed emergency stop or guard,
  roller shutters isolated by closing force or damaged slats
  above stated ceilings or a failed safety edge or brake, and
  waste compactors isolated by a load test below rated capacity,
  hydraulic pressure above a stated ceiling or a failed interlock
  or ram.
- `escalators.py` / `pressure_vessels.py` / `cold_rooms.py` /
  `vehicle_lifts.py` — escalators isolated by brake distance or
  missing comb teeth above stated ceilings or a failed emergency
  stop or skirt switch with handrail failure reported, pressure
  vessels isolated by test pressure below design pressure, wall
  loss above a stated ceiling or a failed relief or drain valve,
  cold rooms isolated by pull-down time or door seal gap above
  stated ceilings or a failed compressor or temperature alarm,
  and vehicle lifts isolated by a load test below rated capacity,
  arm wear above a stated ceiling or a failed safety lock or
  cable.
- `fire_sprinklers.py` / `pool_plants.py` / `scaffold_towers.py` /
  `welding_sets.py` — fire sprinklers isolated by pressure below
  the stated minimum, obstructed heads above a stated ceiling or
  a failed pump or alarm valve with gauge failure reported, pool
  plants isolated by free chlorine below the stated minimum,
  combined chlorine above a stated ceiling or a failed
  circulation pump or dosing unit, scaffold towers isolated by a
  load test below rated capacity, damaged boards above a stated
  ceiling or a failed guardrail or castor brake, and welding
  sets isolated by insulation below the stated minimum, damaged
  cables above a stated ceiling or a failed earth clamp or
  thermal cutout.
- `fire_extinguishers.py` / `water_heaters.py` / `tail_lifts.py` /
  `extraction_hoods.py` — fire extinguishers isolated by gauge
  pressure below the stated minimum, damaged parts above a stated
  ceiling or a failed hose or nozzle with gauge failure reported,
  water heaters isolated by stored temperature below the stated
  minimum, outlet temperature above a stated ceiling or a failed
  thermostat or relief valve, tail lifts isolated by a load test
  below rated capacity, damaged parts above a stated ceiling or a
  failed hydraulic or safety bar, and extraction hoods isolated
  by face velocity below the stated minimum, blocked filter above
  a stated ceiling or a failed fan or damper.
- `fire_doors.py` / `car_park_barriers.py` /
  `commercial_dishwashers.py` / `laundry_dryers.py` — fire doors
  isolated by perimeter gap above the stated ceiling, damaged
  seals above a stated ceiling or a failed closer or latch with
  signage failure reported, car park barriers isolated by closing
  force above the stated ceiling, damaged parts above a stated
  ceiling or a failed motor or safety loop, commercial
  dishwashers isolated by wash temperature below the stated
  minimum, cycle time above a stated ceiling or a failed heater
  or pump, and laundry dryers isolated by exhaust temperature
  above the stated ceiling, lint blockage above a stated ceiling
  or a failed drum or overheat cutout.
- `commercial_ovens.py` / `ice_machines.py` / `stairlifts.py` /
  `window_cradles.py` — commercial ovens isolated by oven
  temperature below the stated minimum, temperature deviation
  above a stated ceiling or a failed thermostat or door seal with
  display failure reported, ice machines isolated by output below
  the stated minimum, scale buildup above a stated ceiling or a
  failed compressor or condenser, stairlifts isolated by travel
  time above the stated ceiling, damaged parts above a stated
  ceiling or a failed brake or safety sensor, and window cradles
  isolated by a load test below the stated minimum, damaged wire
  strands above a stated ceiling or a failed brake or overspeed
  governor.
- `mobility_scooters.py` / `hearing_loops.py` / `water_softeners.py` /
  `heat_pumps.py` — mobility scooters isolated by battery range
  below the stated minimum, tyre wear above a stated ceiling or
  a failed brake or steering with light failure reported, hearing
  loops isolated by field strength below the stated minimum,
  background noise above a stated ceiling or a failed amplifier
  or loop cable, water softeners isolated by salt level below
  the stated minimum, output hardness above a stated ceiling or
  a failed resin tank or control valve, and heat pumps isolated
  by coefficient of performance below the stated minimum,
  refrigerant leak above a stated ceiling or a failed compressor
  or fan.
- `rainwater_tanks.py` / `pressure_washers.py` / `dehumidifiers.py` /
  `water_coolers.py` — rainwater tanks isolated by stored level
  below the stated minimum, filter blockage above a stated
  ceiling or a failed pump or overflow valve with gauge failure
  reported, pressure washers isolated by outlet pressure below
  the stated minimum, hose damage above a stated ceiling or a
  failed pump or trigger, dehumidifiers isolated by extraction
  rate below the stated minimum, tank level above a stated
  ceiling or a failed compressor or humidistat, and water coolers
  isolated by flow rate below the stated minimum, outlet
  temperature above a stated ceiling or a failed chiller or pump.
- `attention.py` — severity-ordered coordinator list aggregating
  attention items across every subsystem (safeguarding counts only);
  bespoke rounds share `item_adder` from `attention_common.py`.
- `transfer.py` — validated, all-or-nothing JSON export/import
  (schema v41, with v1-v40 bundles accepted and defaulted).
- `errortracking.py` — optional Sentry capture of unexpected
  exceptions only, gated by `CASEBRIDGE_SENTRY_DSN`; domain refusals
  and client data are never sent.
- `csv_import.py` — CSV import with per-row savepoints and line-level
  failure reporting; CSV export written `0600`.
- `observability.py` + `observability_metrics.py` — structlog JSON
  logging, health reporting (integrity/schema/counts),
  Prometheus-format metrics. No client data in logs or labels.
  Bespoke round counts declare `"key: SQL tail"` rows run by
  `declared_counts` in `observability_common.py`.
- `listing.py` — declared list queries: domain list functions declare
  table, columns/detail function, order and filters once;
  `detail_list` maps ids through the domain detail function and
  `row_list` returns row dicts. Filters evaluate in declaration order
  so validation precedence matches the hand-written bodies replaced.
- `cli.py` / `cli_parser.py` / `cli_handlers.py` — parse, dispatch to
  one service function, format text or JSON. No domain rules. Core,
  operations, governance, planning and people commands declare once
  in `commands_core.py` / `commands_ops.py` / `commands_gov.py` /
  `commands_plan.py` / `commands_people.py`, and domain groups in
  `commands_governance.py` … `commands_air_continuity.py`, with parser arguments
  and dispatch derived from the domain function signatures by
  `command_spec.py`; rounds 26–40 derive theirs from the equipment
  specs. Only the report/csv/export/import/audit commands remain
  bespoke in `cli_parser.py` / `cli_handlers.py`.

## Invariants

- Every mutation requires a non-blank actor and writes an audit entry in
  the same transaction as the change.
- Rule checks re-read state inside the write transaction, so a check and
  its write cannot be split by a concurrent writer.
- State machines refuse illegal transitions with `invalid_state` rather
  than silently succeeding.
- Partial or refused operations never report success: typed errors map to
  exit code 1 (domain refusal) or 2 (unusable input).

## Data and egress

All data stays in one local SQLite file. Egress is explicit only:
`export` (JSON) and `csv-export` write to a path the operator chooses,
both `0600`. Structured logs carry command/outcome/duration only;
metrics are aggregate gauges with table labels only. Audit entries
store the actor, action, entity, and a short operational detail.

## Schema

- v2: `waitlist_entries`, `deadline_rules`, occurrence-chain columns.
- v3: `clinic_sessions`, `session_staff`, `session_interpreters`,
  `session_bookings`, `checklist_templates` (+ items, and
  `documents.template_item_id`), `partners`, `referrals.partner_id`,
  `referral_followups`, and matter outcome columns.
- v4: `volunteers` (+ trainings, supervisions, hours), `programmes`,
  `grants` (+ budget lines, expenses), `feedback_surveys` (+
  anonymised responses), `retention_policies` and `retention_items`.
- v5: `grant_payments` instalments.
- v6: `outreach_locations`, `outreach_visits`, `qa_reviews`
  (+ items, actions), `safeguarding_incidents`, `board_members`,
  `governance_meetings`, `meeting_attendance`,
  `governance_decisions`.
- v7: `strategic_plans` (+ objectives, KPIs, measurements), `risks`
  (+ actions), `premises` (+ checks, maintenance jobs),
  `digital_sessions` (+ attendees).
- v8: `impact_outcomes` (+ indicators, measurements, evidence),
  `wellbeing_checkins`, `caseload_reviews` (+ actions),
  `interpreter_credentials` (+ reviews, feedback),
  `partnership_mous` (+ commitments, joint protocols).
- v9: `involvement_panels` (+ members, meetings, attendance,
  recommendations, expenses), `recruitment_campaigns`
  (+ applications, interviews, checks, events), `schedule_reviews`
  (+ policy decisions), `destruction_batches` (+ items, log),
  `annual_reports` (+ sections, figures).
- v10: `equality_profiles` (+ benchmarks, actions),
  `language_access_plans` (+ provisions, materials, requests),
  `supervision_arrangements` (+ sessions, actions),
  `funder_report_packs` (+ requirements, figures, queries).
- v11: `education_modules` (+ sessions, registrations),
  `referral_pathways` (+ steps, uses), `journey_maps`
  (+ stages, touchpoints, pain points),
  `accreditation_frameworks` (+ criteria, cycles, assessments,
  actions, visits).
- v12: `probono_members` (+ placements), `limitation_entries`
  (+ acknowledgements), `complaints` (+ learning actions),
  `grant_milestones`.
- v13: `staff_absences` (+ handover items), `correspondence_items`,
  `policies` (+ acknowledgements), `suppliers`,
  `supplier_contracts`, `purchase_orders`, `supplier_invoices`.
- v14: `cpd_requirements`, `cpd_activities`, `cpd_goals`, `assets`
  (+ events, audits, audit items), `data_requests`, `data_breaches`
  (+ actions), `insurance_policies`, `insurance_claims`.
- v15: `fundraising_appeals`, `donors`, `donations`,
  `donation_pledges`, `timesheets`, `time_entries`,
  `matter_disbursements`, `client_expense_claims`, `it_systems`,
  `system_access_grants`, `access_reviews` (+ items).
- v16: `rota_periods`, `rota_shifts`, `rota_swaps`,
  `onboarding_cases`, `onboarding_tasks`, `probation_reviews`,
  `safety_incidents`, `safety_actions`, `backup_jobs`,
  `backup_runs`, `restore_tests`.
- v17: `rooms`, `room_bookings`, `appraisal_cycles`, `appraisals`,
  `appraisal_objectives`, `travel_claims`, `site_keys`,
  `key_issues`.

Older databases upgrade in place; existing rows are untouched.
