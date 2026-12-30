# Casebridge domain catalogue

What each operational area records and derives. The command
reference is in `commands.md`; this catalogue moved out of the
README in round 41 so the README stays a short practical opening.

## Sessions, templates, partners, funders

Clinic sessions (`session-create`/`session-book`) seat clients with a
waitlist, flag languages still needing an interpreter, and track
attendance. Checklist templates (`checklist-template-add`,
`checklist-apply`) apply a matter type's document list without
duplicating what is already there. Partners (`partner-add`) give
referrals a roster with issue coverage and response targets, and
`referral-followup-*` keeps hand-offs from being forgotten.
`report-funder` emits anonymised aggregates with small-cell
suppression. See `docs/sessions-and-partners.md`.

## Volunteers, funding, feedback, retention

Volunteers move through a recruitment pipeline; activation requires
current induction, safeguarding and confidentiality training plus a
named supervisor, and supervision/hours are tracked with an overdue
report. Programmes carry funding grants in integer cents with
category budget lines, expense ceilings, burn rate and projected
exhaustion. Feedback surveys are anonymised by construction (no
client reference; invitation tokens stored only as hashes) and
reported with small-cell suppression. Retention policies schedule
closed files for review, archive or recorded destruction, and a
legal-hold flag blocks disposition. See
`docs/volunteers-funding-feedback-retention.md`.

## Outreach, QA, safeguarding, governance

Outreach venues and mobile-clinic visits are scheduled without
double-booking venue, vehicle, or staff. QA reviews sample matter
files against an administrative checklist by an independent reviewer,
with corrective actions tracked to closure. Safeguarding incidents
are restricted to supervisor/coordinator staff, audit-logged on every
view, and reported only as aggregate counts. Board meetings require
quorum to be held, record conflict declarations, and feed a decisions
register with owners and due dates. See
`docs/outreach-qa-safeguarding-governance.md`.

## Strategy, risks, premises, digital inclusion

Strategic plans hold themed objectives and KPIs measured per period
with direction-aware attainment and RAG bands; only one plan is
active at a time. The risk register scores likelihood x impact,
tracks mitigation actions and residual scores, and refuses closure
with open actions. Premises records cover tenure/leases, statutory
checks (fire, electrical, gas, water, accessibility, security,
asbestos) with follow-up scheduling, and maintenance jobs with
estimate/actual costs. Digital inclusion sessions book attendees
with or without a person record, track confidence before/after and
device loans, and report attendance and skill gain in aggregate.
See `docs/strategy-risks-premises-digital.md`.

## Impact, wellbeing, interpreter QA, partnerships

Impact outcomes form a short/medium/long theory-of-change hierarchy
with baseline-to-target indicators, non-overlapping measurements
and evidence-strength records; unsupported claims are flagged.
Staff wellbeing check-ins (energy/workload/support) report only in
aggregate with small-cell suppression, and caseload reviews propose
capacity-checked transfers off overloaded staff. Interpreter QA
tracks credentials, observed-practice reviews with derived results
and feedback, combining into a booking-eligibility check with
language coverage. Partnership memoranda move draft to signed to
active (one per partner) with per-side commitments and versioned
joint-working protocols. See
`docs/impact-wellbeing-qa-partnerships.md`.

## Involvement, recruitment, records, annual report

Service-user involvement panels track consent-based membership with
accessibility needs, quorate meetings, recommendations the clinic
must answer with an owner, due date and written response, and
participation expense claims. Volunteer recruitment adds campaigns
with targets, applications gated by structured interviews and
verified reference/identity checks, info events and a funnel report.
Records governance adds retention schedule reviews (keep/amend/
retire per policy, applied on completion) and witnessed destruction
batches with an immutable log and verifiable certificates. The
annual report pack collects system figures from live period data,
requires independent verification and board approval before
publication, and renders Markdown or JSON. See
`docs/involvement-recruitment-records-annual.md`.

## Equality, language access, supervision, funder packs

Equality monitoring records protected characteristics only with
live consent (withdrawal erases them), reports aggregates with
small-cell suppression against recorded population benchmarks, and
turns disparities into owned actions; characteristics never feed
screening or matter decisions and never export as a CSV register.
Language access planning matches recorded person-language demand
to provisions per channel, translated materials with review dates,
and a fulfilment log for individual requests, reporting gaps and
demand-weighted coverage. Casework supervision gives every
caseworker a named supervisor and cadence, records held sessions
and evidence-backed actions, and reports overdue supervision and
unsupervised caseworkers. Funder reporting packs assemble
requirements with evidence, figures collected from live aggregates
and independently verified, and funder queries tracked to
response, with submission gated on readiness. See
`docs/equality-language-supervision-funder.md`.

## Education, pathways, journey, accreditation

Community legal education runs general-information modules and
sessions (never individual advice): modules carry review dates and a
session cannot be confirmed from an inactive or review-overdue
module, registrations waitlist at capacity and promote in order, and
attendance records confidence gain. Referral pathways map the agreed
route per issue area with ordered steps, partners and handoff
methods; activation is readiness-gated and real referrals are
tracked along the map with deviations recorded. Client journey
mapping describes intended stages, records touchpoints with waits
and friction (no case substance), and turns repeated friction into
owned pain-point actions. Accreditation readiness tracks external
standards as weighted criteria: self-assessment against evidence,
independent verification, mandatory criteria gating submission,
corrective actions, assessor visits and award expiry. See
`docs/education-pathways-journey-accreditation.md`.

## Pro bono, limitation diary, complaints, milestones

The pro bono panel matches external volunteers to matters with an
explainable score (issue coverage, client language, free capacity,
fair rotation) and hard blockers for recorded exclusions, capacity
and status; placements track offers, declines with reasons, and
completed hours. The limitation diary records key dates entered by
staff from their own file — Casebridge never calculates a limitation
period — with warning windows, acknowledgement tracking, escalation
of unacknowledged entries, and a supersede chain for corrections.
Complaints enforce an independent handler (never the matter lead),
acknowledgement/response targets, outcomes, and learning actions
that must finish before closure. Grant milestones track funder
deliverables with dependencies, evidence-backed submission,
independent verification, waivers with reasons, and weighted
completion per grant. See
`docs/probono-limitation-complaints-milestones.md`.

## Absence, correspondence, policies, procurement

Staff absence requests are decided by a supervisor or coordinator
(never the requester); absences over five days with open matters or
deadlines in the window need named cover, cover cannot themselves be
absent, and handover items must resolve before completion. No medical
detail is stored and the absence kind never exports. The
correspondence log tracks inbound/outbound handling with response due
dates, unique references and direction-specific states; subjects and
counterparties never export as a CSV register. The policy register
tracks clinic procedures by code and version: approval by someone
other than the owner supersedes the prior active version, review
dates are enforced, and staff acknowledgements are measured against
active staff. Procurement registers suppliers and contracts (notice
deadlines derived from end date minus notice period, late notice
needs a recorded agreement), purchase orders approved by someone
other than the requester, and invoices matched to orders with
variance notes for excess and segregation before payment. See
`docs/absence-correspondence-policies-procurement.md`.

## CPD, assets, data protection, insurance

Staff CPD requirements set verified-minutes targets per role and
period (no overlapping active requirements); only linked activities
count, verification is by a supervisor/coordinator and never the
staff member, and development goals track evidence-backed progress.
The asset register records custody events, servicing and warranty
dates, approved disposal (never by the custodian), and stocktakes
that snapshot live assets and surface missing/damaged discrepancies.
Data-protection rights requests carry derived deadlines, an identity
verification gate before completion, and extensions only before the
deadline; breaches derive a regulator deadline, require containment
notes and root causes, and keep summaries out of listings, audit
details and CSV exports. Insurance policies allow one active policy
per cover type (renewals supersede), report expected-cover gaps and
renewal windows, and track claims against policy periods, excesses
and coverage limits. See `docs/cpd-assets-data-insurance.md`.

## Donations, timesheets, disbursements, IT access

Fundraising appeals carry targets and restriction flags; donations
record donor, method, restriction and gift-aid declarations (never
tax calculations), thanking is tracked against a 7-day target, and
recurring pledges advance instalment by instalment with overdue
flags. Duplicate donors merge without widening contact consent.
Weekly timesheets split minutes by category and matter, are approved
by a supervisor or coordinator (never the staff member), and lock for
payroll preparation; overtime is recorded minutes beyond contracted
minutes, never a pay calculation. Matter disbursements and client
expense claims are approved with segregation of duties and a
supervisor threshold, paid only once approved, and tracked through
partial recovery or recorded write-off. The IT register records
systems, owners, licence seats and renewals; access grants are
seat-capped, admin grants need a supervisor grantor, periodic reviews
apply their revoke decisions, and a deprovisioning sweep revokes
every grant a leaver holds. No passwords or secrets are stored. See
`docs/donations-timesheets-disbursements-it.md`.

## Rota, onboarding, safety, backups

Duty rota periods publish only with full required cover on every
day; shifts are overlap- and rest-checked (11 hours minimum), and a
published shift changes hands only through a swap approved by a
supervisor or coordinator who is neither party. Onboarding seeds a
standard induction checklist with derived due dates; mandatory
tasks need evidence or a supervisor waiver, probation reviews are
held by someone who is neither the starter nor their buddy, and
completion requires a passed final review. The workplace safety
log records injuries and near misses affecting staff, volunteers
and visitors (distinct from the restricted client safeguarding
log), with independent investigation, corrective actions gating
closure, and staff-flagged external reports recorded before an
incident can close; medical detail is never stored. Backup jobs
attach to IT systems with schedule, retention and encryption flags;
runs record success or failure, staleness is judged only against
the clinic's own stale-after target, and restore tests by someone other than the job owner
prove backups can be read back. See
`docs/rota-onboarding-safety-backups.md`.

## Rooms, appraisals, travel, keys

Rooms carry capacity and access features (step-free, hearing loop,
confidential); bookings are clash- and capacity-checked, repeating
series book atomically, and client meetings in non-confidential
rooms are flagged. Appraisal cycles give each staff member one
review per cycle by a supervisor or coordinator who is never
themselves, with weighted objectives, recorded outcomes and
carry-over into the next cycle; ratings are the reviewer's recorded
judgement and never export. Travel claims snapshot the mileage
arithmetic at claim time, refuse likely duplicates, and separate
segregated approval from payment so both age visibly. The site-key
register tracks physical keys, fobs and cards by label and holder,
keeps lost keys visible, flags keys held by inactive staff, and
reconciles physical key-cabinet counts; key codes and combinations
are never stored. See `docs/rooms-appraisals-travel-keys.md`.

## Petty cash, supplies, training, originals

Petty cash floats are held by a named custodian up to a limit; the
balance is derived from top-ups, spends and refunds, and independent
reconciliation counts snapshot the expected balance so variances stay
visible until resolved. Consumables inventory derives stock from
movements, flags items at or below reorder level with a suggested
order quantity, and resolves physical-count variances with a
correcting adjustment. External training courses book staff places
with a FIFO waitlist, refuse overlapping bookings for the same staff
member, and record attendance without awarding CPD credit. The
original-documents register tracks clients' originals by reference
and storage location with a custody event for every movement; return
requires a recorded identity check, and overdue or lost originals
stay visible until resolved. See
`docs/petty-supplies-training-originals.md`.

## Transport, lone working, agency interpreters, waste

Client transport vouchers are issued from prepaid batches whose stock
is derived, never over-issued, with outstanding face value, low-stock
and past-expiry visibility; issue reasons never export. Lone-working
sessions are planned with a named buddy, check-ins that can extend the
expected return, and buddy escalation when a worker is overdue;
location details never export. External interpreter agencies declare
language and mode coverage, bookings snapshot a whole-hour cost
estimate, confirmation is overlap-checked, and unconfirmed-soon and
past-unresolved bookings stay visible; contacts, interpreter names
and confirmation references never export. Confidential-waste bins
track fill level, a bin at 90% or more needs a scheduled collection,
and collection requires a witness and a certificate reference; bin
locations and certificate references never export. See
`docs/transport-lonework-agency-waste.md`.

## Visitors, post room, first aid, utilities

Visitors sign in with a named host and a badge held by one visitor
at a time, so the on-site list is an evacuation rollcall and
overstayed badges surface; visitor names never export. Outgoing
mail and courier dispatches are prepared, sent (tracked services
need a tracking reference) and recorded delivered, returned or
lost; franked postage deducts from a credit balance that can never
go negative. First-aid kits and defibrillators are checked on an
interval: a failed check takes the item out of service, a use
requires a restock check, and premises without a ready kit or
defibrillator are named. Utility meters state their tariff up
front, readings never run backwards except across a dial rollover,
and bill variance against the tariff is derived. See
`docs/visitors-post-firstaid-utilities.md`.

## Fire safety, cleaning, helpdesk, PPE

Fire equipment is checked on an interval: a failed check takes the
item out of service, service-overdue items surface, and drills with
issues stay open until their follow-up is closed; premises without
a recent drill are named. Cleaning schedules generate visits that
are completed with actual minutes and a quality outcome, missed or
cancelled, with derived completion and quality rates and tracked
issues. Internal helpdesk tickets derive their due date from
priority, move through a guarded lifecycle with append-only
updates, and report overdue, unassigned and within-SLA posture.
PPE availability is derived from issues and returns, expired stock
cannot be issued, and below-reorder items surface. Location
detail, cleaner names, ticket subjects and update bodies never
export. See `docs/fire-cleaning-helpdesk-ppe.md`.

## PAT testing, reminders, parking, library

Appliances are PAT-tested on an interval: a failed check takes the
appliance out of service and must name the fault, only a later pass
returns it, and the next due date is derived. Appointment reminders
are scheduled on a stated channel and consent basis and never sent
by this tool; staff record attempts, undelivered attempts
reaching the clinic-chosen limit fail the reminder, and only a sent reminder can be confirmed.
Parking permits grant one bay to one holder for a stated range with
overlap refusal; revocation frees the bay and holder names and
vehicle registrations never export. Library availability is derived
from copies minus outstanding loans, due dates are derived, and a
lost loan shrinks total copies. See
`docs/pat-reminders-parking-library.md`.

## Water, emergency lighting, DSE, access equipment

Water outlets are flushed on an interval with a derived verdict: a
short flush cannot pass, hot outlets must reach 50.0C and cold
outlets stay at or below 20.0C, and a failed check takes the outlet
out of service. Emergency light duration tests only pass when the
light ran for its rated minutes. Workstation assessments cannot be
self-assessments, raise owned actions, and derive an annual review
date. Access equipment inspections quarantine failed ladders and
towers until a remedied pass. See
`docs/water-lighting-dse-access.md`.

## Asbestos, COSHH, lost property, Gift Aid

Asbestos materials record condition inspections: poor or damaged
material must require a named action and stays action-required until
remedied or removed. Chemicals track stock that can never go
negative, expiry, and control assessments that quarantine stock when
controls are missing. Lost property is held for a derived retention
deadline (minimum periods for valuables and documents) before
disposal or donation, and returns require an identity check. Gift Aid
claims batch declared donations once per period with the reclaim
derived at the basic rate; rejection or cancellation releases the
donations for a corrected claim. See
`docs/asbestos-coshh-lost-giftaid.md`. Pest contracts derive visit
due dates and treatment state from recorded visits, and unresolved
high activity cannot be ended. Gritting salt stores can never go
negative or over capacity, and runs deduct stock in the same
transaction. CO2 readings are judged by derived band, with poor air
requiring a ventilation action. Continuity exercises spawn owned,
dated actions that stay open until done. See
`docs/pest-gritting-air-continuity.md`. Lifts are isolated by failed
services until a later pass, and heating checks judge flow
temperature and pressure against stated bands. Fridge temperature
logs are judged against each unit's stated maximum, with quarantine
after repeated warm logs. Defibrillator readiness derives from pad
and battery expiry plus the latest check. See
`docs/lifts-heating-fridges-aed.md`. Generator readiness derives
from load tests, start state and the fuel reserve floor, and EV
chargers leave service on a failed inspection until a later pass.
CCTV retention is judged against each camera's stated target, and
solar generation against the stated expectation for the day. See
`docs/generators-chargers-cctv-solar.md`. UPS readiness derives
from discharge tests, the battery health floor and each unit's
stated runtime target, and intruder alarm panels leave service on
failed zones, battery or signalling. Aircon services judge the
measured cooling drop against a stated floor, and automatic doors
are isolated by failed sensors, safety edge or closing force above
the ceiling. See `docs/ups-alarms-aircon-doors.md`. Lightning systems are isolated by failed conductors, broken
continuity or earth resistance above the stated ceiling, and air
compressors by a failed relief valve or working pressure above the
stated maximum. Fuel tank bund adequacy derives from the 110
percent rule with leak isolation and reserve-level reporting, and
emergency shower flow is judged against stated floors. See
`docs/lightning-compressors-tanks-showers.md`. Gas detectors are
isolated by failed sensors, a failed alarm or span error above ten
percent with zero drift reported, and fire dampers by failed
release, incomplete blade closure or obstruction. Smoke vent
opening is judged against a stated angle floor with available area
totalled, and sewage pumping stations run degraded on standby
until every pump or the float switch fails. See
`docs/gas-dampers-vents-sewage.md`. Fume cupboards are isolated by
face velocity below a stated floor, a failed sash alarm or failed
containment with flow-monitor failure reported, and autoclaves
by temperature or hold below stated floors, a failed door seal or
biological indicator. Hoists are isolated below the safe working
load or by a failed brake or emergency lowering, and dock
levellers by platform drift above a stated ceiling or failed lip
or hydraulics. See `docs/cupboards-autoclaves-hoists-levellers.md`.
Forklifts are isolated by a load test below rated capacity, chain
wear above a stated ceiling or a failed brake or mast with beacon
failure reported, and racking bays by upright lean above a stated
ceiling, missing beam clips or a damaged upright. Access
platforms are isolated below platform capacity or by a failed
tilt alarm or emergency descent, and dust extractors by capture
velocity below a stated floor or a failed duct or filter. See
`docs/forklifts-racking-platforms-extractors.md`.

Overhead cranes are isolated by a load test below rated capacity,
rope wear above a stated ceiling or a failed brake or limit switch
with horn failure reported, and conveyor belts by throughput below
the rated throughput, belt wear above a stated ceiling or a failed
emergency stop or guard. Roller shutters are isolated by closing
force or damaged slats above stated ceilings or a failed safety
edge or brake, and waste compactors by a load test below rated
capacity, hydraulic pressure above a stated ceiling or a failed
interlock or ram. See
`docs/cranes-conveyors-shutters-compactors.md`.

Escalators are isolated by brake distance or missing comb teeth
above stated ceilings or a failed emergency stop or skirt switch
with handrail failure reported, and pressure vessels by test
pressure below design pressure, wall loss above a stated ceiling
or a failed relief or drain valve. Cold rooms are isolated by
pull-down time or door seal gap above stated ceilings or a
failed compressor or temperature alarm, and vehicle lifts by a
load test below rated capacity, arm wear above a stated ceiling
or a failed safety lock or cable. See
`docs/escalators-vessels-coldrooms-vehiclelifts.md`.

Fire sprinklers are isolated by pressure below the stated
minimum, obstructed heads above a stated ceiling or a failed
pump or alarm valve with gauge failure reported, and pool plants
by free chlorine below the stated minimum, combined chlorine
above a stated ceiling or a failed circulation pump or dosing
unit. Scaffold towers are isolated by a load test below rated
capacity, damaged boards above a stated ceiling or a failed
guardrail or castor brake, and welding sets by insulation below
the stated minimum, damaged cables above a stated ceiling or a
failed earth clamp or thermal cutout. See
`docs/sprinklers-poolplants-scaffolds-welding.md`.

Fire extinguishers are isolated by gauge pressure below the
stated minimum, damaged parts above a stated ceiling or a failed
hose or nozzle with gauge failure reported, and water heaters by
stored temperature below the stated minimum, outlet temperature
above a stated ceiling or a failed thermostat or relief valve.
Tail lifts are isolated by a load test below rated capacity,
damaged parts above a stated ceiling or a failed hydraulic or
safety bar, and extraction hoods by face velocity below the
stated minimum, blocked filter above a stated ceiling or a failed
fan or damper. See
`docs/extinguishers-waterheaters-taillifts-hoods.md`.

Fire doors are isolated by perimeter gap above the stated
ceiling, damaged seals above a stated ceiling or a failed closer
or latch with signage failure reported, and car park barriers by
closing force above the stated ceiling, damaged parts above a
stated ceiling or a failed motor or safety loop. Commercial
dishwashers are isolated by wash temperature below the stated
minimum, cycle time above a stated ceiling or a failed heater or
pump, and laundry dryers by exhaust temperature above the stated
ceiling, lint blockage above a stated ceiling or a failed drum or
overheat cutout. See
`docs/firedoors-barriers-dishwashers-dryers.md`.

Commercial ovens are isolated by oven temperature below the
stated minimum, temperature deviation above a stated ceiling or
a failed thermostat or door seal with display failure reported,
and ice machines by output below the stated minimum, scale
buildup above a stated ceiling or a failed compressor or
condenser. Stairlifts are isolated by travel time above the
stated ceiling, damaged parts above a stated ceiling or a
failed brake or safety sensor, and window cradles by a load test
below the stated minimum, damaged wire strands above a stated
ceiling or a failed brake or overspeed governor. See
`docs/ovens-icemachines-stairlifts-cradles.md`.

Mobility scooters are isolated by battery range below the
stated minimum, tyre wear above a stated ceiling or a failed
brake or steering with light failure reported, and hearing
loops by field strength below the stated minimum, background
noise above a stated ceiling or a failed amplifier or loop
cable. Water softeners are isolated by salt level below the
stated minimum, output hardness above a stated ceiling or a
failed resin tank or control valve, and heat pumps by
coefficient of performance below the stated minimum,
refrigerant leak above a stated ceiling or a failed compressor
or fan. See `docs/scooters-loops-softeners-heatpumps.md`.

Rainwater tanks are isolated by stored level below the stated
minimum, filter blockage above a stated ceiling or a failed
pump or overflow valve with gauge failure reported, and
pressure washers by outlet pressure below the stated minimum,
hose damage above a stated ceiling or a failed pump or trigger.
Dehumidifiers are isolated by extraction rate below the stated
minimum, tank level above a stated ceiling or a failed
compressor or humidistat, and water coolers by flow rate below
the stated minimum, outlet temperature above a stated ceiling
or a failed chiller or pump. See
`docs/tanks-washers-dehumidifiers-coolers.md`.

