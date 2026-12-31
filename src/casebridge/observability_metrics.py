"""Prometheus text exposition of the health aggregates."""

from .observability import health
from .observability_gauges import GAUGES
from .store import Store


def metrics_text(store: Store) -> str:
    """Aggregate counts in Prometheus text exposition format.

    Gauges only, labelled by table. No client-identifying labels:
    a scrape endpoint must never become a side channel for who
    sought legal help.
    """
    report = health(store)
    lines = [
        "# HELP casebridge_up Whether the database is intact (1) or degraded (0).",
        "# TYPE casebridge_up gauge",
        f"casebridge_up {1 if report['status'] == 'ok' else 0}",
        "# HELP casebridge_schema_version Database schema version.",
        "# TYPE casebridge_schema_version gauge",
        f"casebridge_schema_version {report['schema_version']}",
        "# HELP casebridge_records Records per table.",
        "# TYPE casebridge_records gauge",
    ]
    for table, count in sorted(report["counts"].items()):
        lines.append(f'casebridge_records{{table="{table}"}} {count}')
    lines += [
        "# HELP casebridge_pending_deadlines Deadlines awaiting resolution.",
        "# TYPE casebridge_pending_deadlines gauge",
        f"casebridge_pending_deadlines {report['pending_deadlines']}",
        "# HELP casebridge_waitlist_waiting Intakes waiting for an offer.",
        "# TYPE casebridge_waitlist_waiting gauge",
        f"casebridge_waitlist_waiting {report['waitlist_waiting']}",
        "# HELP casebridge_pending_followups Referral follow-ups awaiting completion.",
        "# TYPE casebridge_pending_followups gauge",
        f"casebridge_pending_followups {report['pending_followups']}",
        "# HELP casebridge_overdue_followups Referral follow-ups past due.",
        "# TYPE casebridge_overdue_followups gauge",
        f"casebridge_overdue_followups {report['overdue_followups']}",
        "# HELP casebridge_scheduled_sessions Clinic sessions currently scheduled.",
        "# TYPE casebridge_scheduled_sessions gauge",
        f"casebridge_scheduled_sessions {report['scheduled_sessions']}",
        "# HELP casebridge_active_volunteers Volunteers currently active.",
        "# TYPE casebridge_active_volunteers gauge",
        f"casebridge_active_volunteers {report['active_volunteers']}",
        "# HELP casebridge_active_grants Funding grants currently active.",
        "# TYPE casebridge_active_grants gauge",
        f"casebridge_active_grants {report['active_grants']}",
        "# HELP casebridge_legal_holds Retention items under legal hold.",
        "# TYPE casebridge_legal_holds gauge",
        f"casebridge_legal_holds {report['legal_holds']}",
        "# HELP casebridge_retention_due Retention items due for disposition.",
        "# TYPE casebridge_retention_due gauge",
        f"casebridge_retention_due {report['retention_due']}",
        "# HELP casebridge_open_surveys Feedback surveys currently open.",
        "# TYPE casebridge_open_surveys gauge",
        f"casebridge_open_surveys {report['open_surveys']}",
    ]
    if "omitted_limits" in report:
        lines.append("# Omitted limits: " + ", ".join(report["omitted_limits"]))
    for key, help_text in GAUGES:
        if key not in report:
            continue
        name = f"casebridge_{key}"
        lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge", f"{name} {report[key]}"]
    if report["database_bytes"] is not None:
        lines += [
            "# HELP casebridge_database_bytes Database file size in bytes.",
            "# TYPE casebridge_database_bytes gauge",
            f"casebridge_database_bytes {report['database_bytes']}",
        ]
    return "\n".join(lines) + "\n"
