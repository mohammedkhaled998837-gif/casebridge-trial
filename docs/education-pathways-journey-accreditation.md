# Education, pathways, journey, accreditation

Round 10 adds four operations-only subsystems. None of them records
legal advice given to an individual: education is general legal
information, pathways map agreed referral routes, journey mapping
records service touchpoints, and accreditation tracks organisational
standards and evidence.

## Community legal education

Modules (`education-module-create`) hold general-information material
with learning outcomes and a review due date. A module must be active
before a session using it can be confirmed, and confirmation is
refused when the module review falls due before the session date, so
out-of-date material is reviewed before it is taught again.

Sessions (`education-session-create`, or a recurring
`education-session-series`) name a facilitator, capacity, language,
audience and venue. Facilitator double-booking is refused.
Registrations enforce capacity with a waitlist that promotes in
registration order when a place frees; attendance records
self-reported confidence before/after and satisfaction.
`report-education` summarises reach by topic and language, attendance
rate, mean confidence gain, overdue open sessions and modules past
their review date. Cancelling a session cancels its registrations.

## Referral pathways

A pathway (`pathway-create`) maps the agreed route for one issue
area and entry point: ordered steps (`pathway-step-add`) with owner,
expected days, partner, handoff method and required documents.
`pathway-readiness` lists blockers; activation requires at least a
refer step and a follow-up step, gapless positions, active partners,
a handoff method on refer steps, expected days within target, and a
named owner.

Pathway uses (`pathway-use-start`) link a real referral or intake to
the map. A referral whose partner is not on the pathway is refused,
as is an intake whose issue area does not match. Uses advance
forward only; skipping steps or completing early requires a recorded
deviation reason. `report-pathways` shows uncovered issue areas,
partners on no pathway, review-overdue pathways, stale in-progress
uses, mean completion days and within-target percentage.

## Client journey mapping

Journey maps (`journey-map-create`, optionally seeded with the
default stages first contact, screening, waiting, advice session,
referral, closure) describe intended stages with channel, target
days and owner role. Activation requires at least three gapless
stages and an owner.

Touchpoints (`journey-touchpoint-record`) record what actually
happened for a person: stage, channel, wait days and friction score,
without case substance; intake/matter links must belong to that
person. `journey-person` assembles one person's timeline.
Pain points (`journey-pain-create`) turn repeated friction into
owned actions; high/critical pain points require an owner, and
resolution requires a resolution plus evidence. `report-journey`
aggregates waits and friction by stage, derives real
intake-to-matter and matter-duration means from operational records,
and lists overdue pain points and maps past review.

## Service accreditation readiness

Frameworks (`accreditation-framework-create`) hold criteria with
category, mandatory flag and weight; `accreditation-criteria-seed`
adds a starter standard (governance, case-file QA, language access,
supervision, funder reporting, safeguarding, records, equality).
Starting a cycle (`accreditation-cycle-create`) creates a pending
assessment for every criterion so readiness denominators are honest.

Assessments (`accreditation-assess`) require evidence for met/partial
results and a rationale for not-applicable; re-assessing clears
verification. Verification (`accreditation-verify`) must be by
someone other than the assessor. Readiness
(`accreditation-cycle-readiness --partial-credit-percent N`) is
weight-based: how much of a criterion's weight a partial result earns
is the clinic's own choice, stated explicitly and never invented, and
mandatory
criteria gate submission: a cycle cannot be submitted while a
mandatory criterion is unmet, unevidenced or unverified. Corrective
actions require evidence to complete. Awards and conditional awards
require a completed assessor visit; awards require an expiry date,
conditional awards require open conditions or a decision note, and
refusals require a decision note. `report-accreditation
--partial-credit-percent N` lists
readiness per cycle, overdue actions, awards expiring within 180
days and expired awards not yet marked expired.

## Cross-cutting

All four subsystems feed the attention report, health counts,
Prometheus gauges, JSON export/import (schema v11; v1-v10 bundles
still import) and CSV register exports (`education_modules`,
`education_sessions`, `pathways`, `pathway_uses`, `journey_maps`,
`pain_points`, `accreditation_cycles`, `accreditation_actions`).
Registrations and touchpoints are not CSV registers because they
identify individuals.
