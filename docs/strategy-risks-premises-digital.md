# Strategy, risk register, premises, digital inclusion

Round 6 adds the management layer around the clinic. Everything here
is service administration; no client case detail is recorded.

## Strategic planning and KPIs

A `plan-create` draft holds objectives (`objective-add`, themed:
access, quality, people, finance, partnerships, digital). A plan can
only become `active` with at least one objective, and only one plan
is active at a time. `objective-update` tracks status and progress;
100% progress must be recorded as `achieved`.

KPIs (`kpi-add`) attach to an objective or stand alone, with a unit,
a direction (`higher` or `lower` is better), an optional baseline, a
target, and a measurement frequency. `kpi-measure` records a period;
periods for one KPI may not overlap. `kpi-list` and `report-strategy`
show latest value, attainment percentage against target in the KPI's
own direction, and a RAG band (green at/above target, amber from 80%,
red below, `no_data` before the first measurement). Retired KPIs keep
their history but refuse new measurements.

## Risk register

`risk-add` scores likelihood x impact on 1-5 scales (low <=4, medium
<=9, high <=15, extreme above). Mitigation actions (`risk-action-add`)
move a risk to `mitigating`; `risk-reassess` records the residual
score and next review date. A risk cannot close while actions are
open. `report-risks` lists open risks by current score with band
counts, overdue reviews, and overdue actions.

## Premises and facilities

`premises-add` records tenure, lease dates, monthly cost, rooms, and
step-free access. Statutory checks (`premises-check-schedule`: fire,
electrical, gas, water, accessibility, security, asbestos) allow one
pending check per kind; completing one can schedule the next.
Maintenance jobs (`maintenance-report`) run reported -> scheduled ->
done/cancelled with estimate and actual costs. Premises with open
jobs cannot be deactivated. `report-facilities` aggregates monthly
cost, overdue and due-soon checks, open/overdue jobs, and leases
ending within 180 days.

## Digital inclusion sessions

`digital-session-schedule` books a topic session (basics, email,
benefits/health online, job search, safety, video calls, forms) at
premises with a lead; venue and lead clashes are refused. Attendees
(`digital-book`) need a person record or just a display name, so
drop-in support stays low-barrier; capacity and duplicate bookings
are enforced. `digital-attendance` records attendance, confidence
before/after (1-5), and device loans; a device can only be out to one
attendee, and a session with devices still out cannot be cancelled.
`report-digital` aggregates sessions held, attendance rate, mean
confidence gain, per-topic totals, and devices still out.

Overdue reviews/actions, extreme risks, overdue checks/jobs, red
KPIs, and unreturned devices also appear in `report-attention`.
