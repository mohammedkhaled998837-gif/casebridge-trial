"""Structured logging (structlog) and health/metrics reporting.

Logs are single-line JSON on stderr via structlog so clinic
operators can ship them to any collector without a parser. Log
records deliberately carry no client names, summaries, or contact
details: only the command, its outcome, and timing. The audit log
in the database remains the record of who did what; these logs
answer "is the tool running and how fast". The ``metrics`` command
emits the same aggregate counts in Prometheus text exposition
format for scraping by standard monitoring.
"""

import os
from collections.abc import Callable

from . import __version__, errortracking, national
from .entries import Conn, Counts, OptText, Record, StrList
from .equipment_common import counts as equipment_counts
from .equipment_specs import EQUIPMENT_SPECS
from .observability_common import DeclaredCount, declared_counts
from .observability_counts_a import COUNTS_11_15
from .observability_counts_b import COUNTS_16_20
from .observability_counts_c import COUNTS_21_25
from .observability_logging import (
    ENV_LOG_LEVEL as ENV_LOG_LEVEL,
    LOG_LEVELS as LOG_LEVELS,
    configure_logging as configure_logging,
    log_event as log_event,
    resolve_log_level as resolve_log_level,
)
from .observability_tables import COUNTED_TABLES
from .store import SCHEMA_VERSION, Store, private_file_mode_decision

# Bespoke health counts before the equipment rounds, in report order.
_BASE_COUNTS: tuple[DeclaredCount, ...] = (
    "pending_deadlines: deadlines WHERE status = 'pending'",
    "waitlist_waiting: waitlist_entries WHERE status = 'waiting'",
    "pending_followups: referral_followups WHERE status = 'pending'",
    ("overdue_followups: referral_followups WHERE status = 'pending' AND due_on < date('now')"),
    "scheduled_sessions: clinic_sessions WHERE status = 'scheduled'",
    "active_volunteers: volunteers WHERE status = 'active'",
    "active_grants: grants WHERE status = 'active'",
    "legal_holds: retention_items WHERE legal_hold = 1",
    (
        "retention_due: retention_items WHERE status IN ('retained', 'archived') "
        "AND NOT (status = 'archived' AND record_type IN "
        "(SELECT record_type FROM retention_policies WHERE action = 'archive')) "
        "AND legal_hold = 0 AND retain_until <= date('now')"
    ),
    "open_surveys: feedback_surveys WHERE status = 'open'",
    (
        "upcoming_outreach_visits: outreach_visits WHERE status IN ('planned', "
        "'confirmed') AND starts_at >= date('now')"
    ),
    ("open_qa_reviews: qa_reviews WHERE status IN ('scheduled', 'in_progress', 'action_required')"),
    "overdue_qa_actions: qa_actions WHERE status = 'open' AND due_on < date('now')",
    "open_safeguarding_incidents: safeguarding_incidents WHERE status != 'closed'",
    (
        "overdue_governance_decisions: governance_decisions WHERE status = "
        "'approved' AND due_on IS NOT NULL AND due_on < date('now')"
    ),
    "open_risks: risks WHERE status != 'closed'",
    ("overdue_premises_checks: premises_checks WHERE done_on IS NULL AND due_on < date('now')"),
    ("devices_out: digital_attendees WHERE device_id != '' AND device_returned_on IS NULL"),
    (
        "overloaded_staff: staff s WHERE s.active = 1 AND s.capacity > 0 AND "
        "(SELECT COUNT(*) FROM matters m WHERE m.lead_staff_id = s.id AND "
        "m.status != 'closed') > s.capacity"
    ),
    "active_mous: partnership_mous WHERE status = 'active'",
    "open_interpreter_feedback: interpreter_feedback WHERE status = 'open'",
    "active_panels: involvement_panels WHERE status = 'active'",
    "unanswered_recommendations: panel_recommendations WHERE status = 'proposed'",
    (
        "open_applications: recruitment_applications WHERE stage IN ('applied', "
        "'screening', 'interview', 'offered')"
    ),
    (
        "overdue_volunteer_checks: volunteer_checks WHERE status IN ('requested', "
        "'received') AND due_on < date('now')"
    ),
    "unpublished_annual_reports: annual_reports WHERE status != 'published'",
    ("consented_equality_profiles: equality_profiles WHERE consent_status = 'consented'"),
    ("open_equality_actions: equality_actions WHERE status IN ('open', 'in_progress')"),
    "active_language_plans: language_access_plans WHERE status = 'active'",
    "language_provision_gaps: language_provisions WHERE status = 'gap'",
    "open_language_requests: language_requests WHERE status = 'open'",
    "unmet_language_requests: language_requests WHERE status = 'unmet'",
    ("active_supervision_arrangements: supervision_arrangements WHERE status = 'active'"),
    ("open_supervision_actions: supervision_actions WHERE status IN ('open', 'deferred')"),
    (
        "overdue_supervision_actions: supervision_actions WHERE status IN "
        "('open', 'deferred') AND due_on < date('now')"
    ),
    ("open_funder_packs: funder_report_packs WHERE status IN ('draft', 'in_review', 'returned')"),
    (
        "overdue_funder_packs: funder_report_packs WHERE status IN ('draft', "
        "'in_review', 'returned') AND due_on < date('now')"
    ),
    "open_funder_queries: funder_report_queries WHERE status = 'open'",
    (
        "upcoming_education_sessions: education_sessions WHERE status IN "
        "('planned', 'confirmed') AND starts_at >= date('now')"
    ),
    "education_waitlisted: education_registrations WHERE status = 'waitlisted'",
    (
        "education_modules_review_overdue: education_modules WHERE status = "
        "'active' AND review_due_on < date('now')"
    ),
    "active_pathways: referral_pathways WHERE status = 'active'",
    "pathway_uses_in_progress: pathway_uses WHERE status = 'in_progress'",
    (
        "pathways_review_overdue: referral_pathways WHERE status = 'active' AND "
        "review_on < date('now')"
    ),
    "active_journey_maps: journey_maps WHERE status = 'active'",
    ("open_journey_pain_points: journey_pain_points WHERE status IN ('open', 'in_progress')"),
    (
        "overdue_journey_pain_points: journey_pain_points WHERE status IN "
        "('open', 'in_progress') AND due_on < date('now')"
    ),
    (
        "accreditation_cycles_in_progress: accreditation_cycles WHERE status IN "
        "('preparing', 'self_assessment', 'evidence_review', 'visit_scheduled', "
        "'submitted')"
    ),
    ("open_accreditation_actions: accreditation_actions WHERE status IN ('open', 'in_progress')"),
    (
        "overdue_accreditation_actions: accreditation_actions WHERE status IN "
        "('open', 'in_progress') AND due_on < date('now')"
    ),
)


# Round health counts in report order: declared rounds 11-25, then
# the equipment rounds from the specs registry.
_ROUND_COUNTS = {**COUNTS_11_15, **COUNTS_16_20, **COUNTS_21_25}
_ROUND_COUNT_FNS: tuple[Callable[[Conn], dict[str, int]], ...] = (
    *(lambda conn, specs=specs: declared_counts(conn, specs) for specs in _ROUND_COUNTS.values()),
    *(lambda conn, specs=specs: equipment_counts(specs, conn) for _round, specs in EQUIPMENT_SPECS),
)


def health(store: Store) -> Record:
    """Operational status: integrity, schema, counts, file posture.

    Returns ``status: ok`` only when SQLite reports the database
    intact and the schema is the version this build expects. Counts
    are aggregate only; no client-identifying data is included.
    """
    conn = store.conn
    integrity = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
    foreign_key_violations = len(conn.execute("PRAGMA foreign_key_check").fetchall())
    schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    counts = {
        table: int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in COUNTED_TABLES
    }
    base_counts = declared_counts(conn, _BASE_COUNTS)
    round_counts: Counts = {}
    for count_fn in _ROUND_COUNT_FNS:
        round_counts.update(count_fn(conn))
    if national.selected() is None:
        round_counts.pop("fuel_tank_bund_inadequate", None)
        round_counts.pop("air_poor_latest", None)
    is_memory = str(store.path) == ":memory:"
    file_mode: OptText = None
    mode_value: int | None = None
    size_bytes: int | None = None
    if not is_memory and store.path.exists():
        stat = store.path.stat()
        mode_value = stat.st_mode & 0o777
        file_mode = oct(mode_value)
        size_bytes = stat.st_size
    problems: StrList = []
    if integrity != "ok":
        problems.append(f"integrity_check: {integrity}")
    if foreign_key_violations:
        problems.append(f"{foreign_key_violations} foreign key violation(s)")
    if schema_version != SCHEMA_VERSION:
        problems.append(f"schema_version {schema_version} != expected {SCHEMA_VERSION}")
    # One decision, shared with the tests: 0o600 exactly on POSIX;
    # on Windows the mode bits do not exist, access comes from the
    # user account, and the note line below says so instead of
    # marking every healthy Windows clinic degraded.
    mode_ok, permissions_note = private_file_mode_decision(mode_value, os.name)
    if not mode_ok:
        problems.append(permissions_note)
    return {
        "status": "ok" if not problems else "degraded",
        "version": __version__,
        "schema_version": schema_version,
        "expected_schema_version": SCHEMA_VERSION,
        "integrity": integrity,
        "foreign_key_violations": foreign_key_violations,
        "database": str(store.path),
        "database_bytes": size_bytes,
        "database_mode": file_mode,
        "database_permissions": permissions_note,
        "log_level": resolve_log_level(),
        **errortracking.status(),
        "counts": counts,
        **base_counts,
        **round_counts,
        **({"omitted_limits": national.omissions("health")} if national.selected() is None else {}),
        "problems": problems,
    }


def metrics_text(store: Store) -> str:
    """Delegate to observability_metrics (split at the 500-line seam)."""
    from .observability_metrics import metrics_text as _metrics_text

    return _metrics_text(store)
