# Operations runbook

## Install and run

```bash
python -m pip install .            # runtime: structlog only
casebridge --db /var/lib/casebridge/clinic.db --actor "Ana Ruiz" init
casebridge --db /var/lib/casebridge/clinic.db --country "United Kingdom" --json health
```

Development setup uses the locked dependency set:

```bash
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps -e .
python -m pytest --cov=casebridge --cov-fail-under=91
ruff check src tests && ruff format --check src tests && mypy
pip-audit -r requirements-dev.txt
```

Dependencies are locked in `uv.lock` (regenerate with `uv lock` and
re-export `requirements-dev.txt`); Dependabot opens weekly update
pull requests for pip and GitHub Actions.

## Environment

| Variable | Meaning |
|---|---|
| `CASEBRIDGE_LOG_LEVEL` | Structured log level (`DEBUG`/`INFO`/`WARNING`/`ERROR`); `--log-level` overrides it |
| `CASEBRIDGE_SENTRY_DSN` | Optional Sentry DSN; enables error tracking when the `sentry` extra is installed |
| `CASEBRIDGE_SENTRY_ENVIRONMENT` | Sentry environment tag (default `production`) |

See `.env.example`. Without a Sentry DSN there are no credentials to
configure and no network access is used. With one, only unexpected
exceptions (command name and error class as tags) are sent — never
domain refusals, arguments, or client data. Install the extra with
`pip install "casebridge[sentry]"`.

## Health, metrics, logs

- Before setup — no `--country` chosen yet — `health`/`status`/
  `metrics` refuse with error code `setup_required` (exit 2) and a
  message naming the first step. No default country is assumed.
- `casebridge health` (alias `status`) reports SQLite integrity,
  schema version, aggregate counts, pending deadlines, waitlist
  depth, database size/permissions, and a `problems` list. Status is
  `ok` only when integrity passes and the file mode is `0600`.
- `casebridge metrics` emits the same aggregates in Prometheus text
  format (`casebridge_up`, `casebridge_records{table=...}`, …) for
  scraping. Labels never identify clients.
- Logs are structlog JSON lines on stderr, one per command, with
  `event`, `level`, `ts`, `command`, `exit_code`, `duration_ms`.
  Record contents are never logged.

Container healthcheck (see `Dockerfile`):

```bash
casebridge --db /data/clinic.db --country "United Kingdom" health
```

## Backup and restore

The database is one SQLite file. Back it up with the JSON export
(portable, validated on import) and/or a filesystem copy taken while
no writer is active:

```bash
casebridge --db clinic.db --actor "Ana Ruiz" export backup-2026-01-31.json
casebridge --db restored.db --actor "Ana Ruiz" import backup-2026-01-31.json
```

Exports identify clients and are written `0600`; store them like the
database itself. Import requires an empty database and validates
every field; v1-v14 bundles import with newer tables defaulted empty.

## Routine jobs

```bash
# Return lapsed waitlist offers to the queue (daily).
casebridge --db clinic.db --actor "Ana Ruiz" waitlist-expire-offers --as-of 2026-02-01
# Catch up recurring deadline occurrences (weekly).
casebridge --db clinic.db --actor "Ana Ruiz" deadline-generate --until 2026-02-07
# Overdue work review.
casebridge --db clinic.db --json report-deadlines --today 2026-02-01
# Volunteer readiness: lapsed training, overdue supervision (weekly).
casebridge --db clinic.db --json report-volunteers --as-of 2026-02-01
# Funding posture: reporting deadlines, burn rate (monthly).
casebridge --db clinic.db --json report-funding --as-of 2026-02-01 --overspend-margin-percent 10 --ending-within-days 60  # your clinic's thresholds
# Retention schedule refresh and due review (monthly). Held items
# never appear as due; destruction needs a named approver.
casebridge --db clinic.db --actor "Ana Ruiz" retention-generate
casebridge --db clinic.db --json report-retention --as-of 2026-02-01
# Outreach rota and QA posture (weekly).
casebridge --db clinic.db --json report-outreach --as-of 2026-02-01
casebridge --db clinic.db --json report-qa --as-of 2026-02-01
# Safeguarding escalations: authorised staff only (daily).
casebridge --db clinic.db --actor "Ana Ruiz" --json safeguarding-escalations --as-staff-id 2 --as-of 2026-02-01
# Governance: overdue decisions and expiring terms (monthly).
casebridge --db clinic.db --json report-governance --as-of 2026-02-01
# Everything needing a decision, severity-ordered (weekly).
casebridge --db clinic.db --json report-attention --as-of 2026-02-01
casebridge --db clinic.db --json report-wellbeing --days 28 --choices-file clinic-choices.json --priority-emergency-weight 3 --priority-high-weight 2 --priority-normal-weight 1 --priority-low-weight 1
casebridge --db clinic.db --json report-interpreter-qa
casebridge --db clinic.db --json report-partnerships
casebridge --db clinic.db --json report-impact
# Involvement and recruitment posture (monthly): unanswered panel
# recommendations, stale applications, overdue volunteer checks.
casebridge --db clinic.db --json report-involvement --as-of 2026-02-01 --unanswered-target-days 10
casebridge --db clinic.db --json report-recruitment --as-of 2026-02-01 --stale-target-days 10
casebridge --db clinic.db --actor "Ana Ruiz" check-expire --as-of 2026-02-01
# Records governance (monthly): schedule review posture, due items
# not yet in a destruction batch, twelve-month forecast.
casebridge --db clinic.db --json report-records --as-of 2026-02-01
# Annual report readiness (quarterly until published).
casebridge --db clinic.db --json report-annual --as-of 2026-02-01
# Equality, language, supervision, funder posture (monthly).
casebridge --db clinic.db --json report-equality
casebridge --db clinic.db --json report-language --as-of 2026-02-01
casebridge --db clinic.db --json report-supervision --as-of 2026-02-01
casebridge --db clinic.db --json report-funder-packs --as-of 2026-02-01
# Education, pathways, journey, accreditation (monthly).
casebridge --db clinic.db --json report-education --as-of 2026-02-01
casebridge --db clinic.db --json report-pathways --as-of 2026-02-01
casebridge --db clinic.db --json report-journey --as-of 2026-02-01
casebridge --db clinic.db --json report-accreditation --as-of 2026-02-01 --partial-credit-percent 40
# Pro bono, limitation diary, complaints, milestones (weekly).
casebridge --db clinic.db --json report-probono --as-of 2026-02-01 --stale-offer-days 10
casebridge --db clinic.db --json report-limitation --as-of 2026-02-01
casebridge --db clinic.db --json report-complaints --as-of 2026-02-01
casebridge --db clinic.db --json report-milestones --as-of 2026-02-01
# Absence cover, correspondence, policies, procurement (weekly).
casebridge --db clinic.db --json report-absence --as-of 2026-02-01
casebridge --db clinic.db --json report-correspondence --as-of 2026-02-01
casebridge --db clinic.db --json report-policies --as-of 2026-02-01
casebridge --db clinic.db --json report-procurement --as-of 2026-02-01
# CPD, assets, data protection, insurance (weekly; breaches daily).
casebridge --db clinic.db --json report-cpd --as-of 2026-02-01
casebridge --db clinic.db --json report-assets --as-of 2026-02-01
casebridge --db clinic.db --json report-data-protection --as-of 2026-02-01
casebridge --db clinic.db --json report-insurance --as-of 2026-02-01
# Donations, timesheets, disbursements, IT access (weekly; leavers same day).
casebridge --db clinic.db --json report-donations --as-of 2026-02-01
casebridge --db clinic.db --json report-timesheets --week-start-on 2026-01-26
casebridge --db clinic.db --json report-disbursements --as-of 2026-02-01
casebridge --db clinic.db --json report-it-access --renewal-window-days 30 --as-of 2026-02-01
casebridge --db clinic.db --actor "Ana Ruiz" access-expire --as-of 2026-02-01
# Rota, onboarding, safety, backups (rota weekly; safety/backups daily).
casebridge --db clinic.db --json report-rota --as-of 2026-02-01
casebridge --db clinic.db --json report-onboarding --as-of 2026-02-01
casebridge --db clinic.db --json report-safety --as-of 2026-02-01 --critical-triage-days 2 --high-triage-days 5 --medium-triage-days 9 --low-triage-days 20
casebridge --db clinic.db --json report-backups --as-of 2026-02-01 --stale-after-days 5
```

## Troubleshooting

- `setup_required` (exit 2): setup not done yet (for example
  `health` before any `--country` is chosen) — the message names
  the first step; no default country is assumed.
- `validation_error` (exit 2): malformed input — the message names
  the field. `rule_violation`/`conflict`/`invalid_state` (exit 1): a
  domain rule refused; the message states the rule.
- Partial CSV import (exit 1 with a JSON report): good rows are in;
  fix the listed lines and re-import only those rows.
- Health `degraded`: read `problems` — usually file permissions
  (`chmod 600 clinic.db`) or a schema newer than the installed build
  (upgrade Casebridge; never downgrade the database by hand).
