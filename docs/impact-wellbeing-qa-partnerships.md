# Impact, wellbeing, interpreter QA, partnerships

Round 7 adds four operational subsystems. None of them records
legal advice or judges a case: impact is aggregate, wellbeing is a
support signal, interpreter QA is administrative, and memoranda
record joint working with partners.

## Impact measurement framework

Outcomes form a theory-of-change hierarchy — `short` outcomes feed
`medium`, which feed `long` — and a parent must sit at a longer
horizon than its child. Outcomes may link to a strategic objective.

```bash
casebridge outcome-add --title "Stable housing" --level long
casebridge outcome-add --title "Tenancies sustained" --level medium --parent-id 1
casebridge indicator-add --outcome-id 2 --name "Sustained at 6 months" \
  --target-value 80 --baseline-value 40 --method "follow-up survey"
casebridge indicator-measure --indicator-id 1 \
  --period-start 2026-01-01 --period-end 2026-03-31 --value 70 --sample-size 120
casebridge evidence-add --outcome-id 2 --title "Follow-up survey Q1" --strength strong
casebridge report-impact
```

Measurement periods for one indicator never overlap. Progress is
baseline-to-target (direction aware) with RAG bands. An outcome
cannot be marked `achieved` without at least one measurement, and
the report flags outcomes whose contribution claim is unsupported
(no measurement or no evidence).

## Staff wellbeing and caseload balancing

Check-ins score energy, workload and support from 1 to 5, once per
staff member per day. Notes are never shown in reports, and
aggregate averages are suppressed when fewer than three staff
checked in, so the data cannot become performance management.

```bash
casebridge wellbeing-checkin --staff-id 1 --energy 3 --workload 4 --support 4
casebridge caseload-load --priority-emergency-weight 3 --priority-high-weight 2 --priority-normal-weight 1 --priority-low-weight 1
casebridge report-wellbeing --days 28 --choices-file clinic-choices.json --priority-emergency-weight 3 --priority-high-weight 2 --priority-normal-weight 1 --priority-low-weight 1
casebridge caseload-review-start --reviewer-staff-id 2
casebridge caseload-propose 1
casebridge caseload-decide 1 --apply
casebridge caseload-review-complete 1
```

Caseload load compares open matters (weighted by the clinic's stated priority weights; none is assumed) with each
member's capacity. A review proposes deterministic transfers off
overloaded staff — lowest-priority matters first, recipients with
most headroom first. Applying re-checks the recipient's capacity
before moving the matter lead; a review cannot complete with
undecided proposals.

## Interpreting quality assurance

Credentials record qualifications, registrations, background
checks and training with issue/expiry/verification dates. Observed
practice reviews score accuracy, terminology and conduct; the
result is derived (`fail` if any score is 2 or below,
`needs_support` below a 3.5 mean, otherwise `pass`). Feedback
items track category and severity to resolution.

```bash
casebridge credential-add --interpreter-id 1 --reference DPSI-123 \
  --issued-on 2025-01-01 --expires-on 2027-01-01 --verified-on 2025-01-10
casebridge interpreter-review --interpreter-id 1 \
  --accuracy 5 --terminology 4 --conduct 5
casebridge interpreter-eligibility 1
casebridge report-interpreter-qa
```

Eligibility requires an active interpreter, a verified unexpired
qualification, no open high-severity feedback, and a latest review
that is not a fail and no more than a year old. The QA report adds
eligible coverage by language and credentials expiring within 90
days.

## Partnership memoranda and joint protocols

An MOU moves `draft -> signed -> active` (one active per partner),
then `expired` or `terminated`. Activation requires a start date,
signing, and at least one active joint protocol. Commitments are
tracked per side (clinic, partner, joint) and completing one needs
an evidence note. Protocols are versioned per area — referral,
data sharing, safeguarding, meetings, escalation — with a
response-time standard; adding a new version retires the old.

```bash
casebridge mou-create --partner-id 1 --title "Joint housing clinic" \
  --starts-on 2026-02-01 --ends-on 2027-01-31 --review-on 2026-08-01
casebridge protocol-add --mou-id 1 --title "Referral pathway" --response-days 3
casebridge mou-transition 1 --status signed
casebridge mou-transition 1 --status active
casebridge commitment-add --mou-id 1 --title "Monthly joint review" \
  --side joint --due-on 2026-03-01
casebridge report-partnerships
```

The partnership report flags MOUs expiring within 90 days, overdue
reviews and overdue commitments. The coordinator attention report
also surfaces overloaded staff, unsupported impact claims,
expiring credentials, open high-severity interpreter feedback and
MOU risks. Schema v8 migration; v1-v7 export bundles still import.
