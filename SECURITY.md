# Security

Casebridge stores records that identify people seeking legal help.
Treat the database and every export as confidential client material.

## Data handling

- The SQLite database file is created with `0600` permissions.
- JSON and CSV exports are written with `0600` permissions from the
  first byte.
- Structured logs (structlog, JSON on stderr) and Prometheus metrics
  carry aggregate operational data only — never client names,
  summaries, or contact details.
- No network access, telemetry, or external services are used.
  Dependencies are locked (`uv.lock`), audited in CI with
  `pip-audit`, and updated via Dependabot pull requests.
- No secrets are stored in the database. There are no credentials to
  configure; do not put passwords or API keys in summaries or notes.

## Attribution, not authentication

Every mutation requires an `--actor` value and writes an audit-log entry.
This is *attribution* for a trusted local workstation: Casebridge does not
authenticate the actor. Anyone with shell access to the database file can
act under any name. Protect the host account and disk accordingly, and do
not expose the database over a network share.

## SQL safety

All values are bound parameters. Table and column identifiers in the few
dynamic queries come only from fixed module-level allowlists, never from
user input.

## Scope

Casebridge is an administrative record system. It does not provide legal
advice and its screening bands, conflict matches, and checklists do not
replace professional judgement or a clinic's own conflict and eligibility
procedures.
