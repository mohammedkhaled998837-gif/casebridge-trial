"""Annual report data pack: collect figures, assemble, render.

System figures are counted from live records inside the report
period, so the published numbers trace back to the same database
the clinic runs on. Recollecting refreshes unverified system
figures but never overwrites a verified one: once a human has
checked a number, changing it is a deliberate correction that
clears verification. The matters-closed outcome breakdown is
collected as its own figures beside the headline figure, so the
breakdown is verified and approved with it: once approved, the
pack shows the saved breakdown, never a live recount that a later
reopen could silently contradict. An approved pack whose saved
breakdown does not add up to the approved figure refuses to
export until the approval is cancelled and the figures reviewed.
The pack bundles the report, its readiness, period breakdowns and
subsystem totals; rendering produces Markdown for humans or JSON
for whoever builds the final document.
"""

import json
import os
from pathlib import Path

from . import (
    helpers,
    impact,
    involvement_actions,
    records_log,
    recruitment_checks,
    settings,
    validation,
)
from .annual_report import OUTCOME_FIGURE_PREFIX, list_reports, report_detail
from .entries import Conn, Record, StrList
from .errors import RuleError, ValidationError
from .store import Store


def _figure_rows(block: str) -> tuple[tuple[str, str, str], ...]:
    """Parse figure declarations, one ``key: label: SQL`` row per line.

    Indented lines continue the previous row.

    Keys must be plain identifiers and unique, labels non-empty and
    queries single SELECT statements; malformed rows refuse at import.
    """
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    logical: StrList = []
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        if logical and raw[:1] in (" ", "\t"):
            logical[-1] += " " + line
        else:
            logical.append(line)
    for line in logical:
        key, sep, rest = line.partition(": ")
        label, sep2, sql = rest.partition(": ")
        if (
            not sep
            or not sep2
            or not label
            or not sql.startswith("SELECT ")
            or ";" in sql
            or not key.isidentifier()
            or key in seen
        ):
            raise ValueError(f"malformed or duplicate figure row {line!r}")
        seen.add(key)
        rows.append((key, label, sql))
    if not rows:
        raise ValueError("figure block declares no rows")
    return tuple(rows)


# key: label: SQL counting rows in [period_start, period_end].
# Session/visit starts are instants, not dates: their rows declare a
# starts_at listing instead, counted between clinic midnights (see
# collect_figures) -- slicing the written date would put a 00:30
# clinic visit on the wrong day.
FIGURE_QUERIES: tuple[tuple[str, str, str], ...] = _figure_rows(
    """
intakes_received: Intakes received: SELECT COUNT(*) FROM intakes WHERE received_on BETWEEN ? AND ?
matters_opened: Matters opened: SELECT COUNT(*) FROM matters WHERE opened_on BETWEEN ? AND ?
matters_closed: Matters closed: SELECT COUNT(*) FROM matters WHERE closed_on BETWEEN ? AND ?
sessions_completed: Clinic sessions completed: SELECT starts_at FROM clinic_sessions WHERE status =
  'completed'
outreach_visits_completed: Outreach visits completed: SELECT starts_at FROM outreach_visits WHERE
  status = 'completed'
volunteers_applied: Volunteer applications: SELECT COUNT(*) FROM volunteers WHERE applied_on
  BETWEEN ? AND ?
volunteer_minutes: Volunteer minutes logged: SELECT COALESCE(SUM(minutes), 0) FROM volunteer_hours
  WHERE worked_on BETWEEN ? AND ?
feedback_responses: Feedback responses: SELECT COUNT(*) FROM feedback_responses WHERE submitted_on
  BETWEEN ? AND ?
panel_meetings_held: Involvement panel meetings held: SELECT COUNT(*) FROM panel_meetings WHERE
  status = 'held' AND held_on BETWEEN ? AND ?
recommendations_implemented: Panel recommendations implemented: SELECT COUNT(*) FROM
  panel_recommendations WHERE implemented_on BETWEEN ? AND ?
recruitment_accepted: Recruitment applications accepted: SELECT COUNT(*) FROM
  recruitment_applications WHERE stage = 'accepted' AND stage_changed_on BETWEEN ? AND ?
records_destroyed: Records destroyed under schedule: SELECT COUNT(*) FROM destruction_log WHERE
  destroyed_on BETWEEN ? AND ?
decisions_implemented: Board decisions implemented: SELECT COUNT(*) FROM governance_decisions
  WHERE status = 'implemented' AND implemented_on BETWEEN ? AND ?
impact_measurements: Impact measurements recorded: SELECT COUNT(*) FROM impact_measurements WHERE
  period_end BETWEEN ? AND ?
"""
)


def _closed_by_outcome(conn: Conn, start: str, end: str) -> dict[str, int]:
    return {
        str(r["outcome_code"] or "unrecorded"): int(r["n"])
        for r in conn.execute(
            "SELECT outcome_code, COUNT(*) AS n FROM matters"
            " WHERE closed_on BETWEEN ? AND ? GROUP BY outcome_code",
            (start, end),
        ).fetchall()
    }


def collect_figures(
    store: Store, actor: str, report_id: int, *, clinic_timezone: str = ""
) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        report = helpers.get_row(conn, "annual_reports", report_id)
        if report["status"] not in ("draft", "in_review"):
            raise ValidationError(f"annual report {report_id} is frozen")
        start, end = str(report["period_start"]), str(report["period_end"])
        start_day = validation.parse_date(start, "period_start")
        end_day = validation.parse_date(end, "period_end")
        settings.clinic_zone(clinic_timezone)
        collected: list[Record] = []
        skipped_verified: StrList = []

        def collect_one(key: str, label: str, value: int) -> None:
            existing = conn.execute(
                "SELECT * FROM annual_report_figures WHERE report_id = ? AND key = ?",
                (report_id, key),
            ).fetchone()
            if existing is not None and existing["verified_on"]:
                skipped_verified.append(key)
                return
            if existing is None:
                conn.execute(
                    "INSERT INTO annual_report_figures (report_id, key, label, value, source,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, 'system', ?, ?)",
                    (report_id, key, label, value, helpers.now_iso(), helpers.now_iso()),
                )
            else:
                helpers.update_fields(
                    conn,
                    "annual_report_figures",
                    existing["id"],
                    value=value,
                    label=label,
                    source="system",
                )
            collected.append({"key": key, "label": label, "value": value})

        for key, label, sql in FIGURE_QUERIES:
            if key in ("sessions_completed", "outreach_visits_completed"):
                value = sum(
                    settings.in_clinic_period(row[0], start_day, end_day, clinic_timezone)
                    for row in conn.execute(sql).fetchall()
                )
            else:
                value = int(conn.execute(sql, (start, end)).fetchone()[0])
            collect_one(key, label, value)
        # Save the outcome breakdown with the headline figure. An
        # outcome that has since disappeared (a reopened matter)
        # recollects to zero unless its figure was already verified,
        # exactly like the headline total beside it.
        outcomes = _closed_by_outcome(conn, start, end)
        stale = [
            str(row["key"])[len(OUTCOME_FIGURE_PREFIX) :]
            for row in conn.execute(
                "SELECT key FROM annual_report_figures WHERE report_id = ?", (report_id,)
            ).fetchall()
            if str(row["key"]).startswith(OUTCOME_FIGURE_PREFIX)
            and str(row["key"])[len(OUTCOME_FIGURE_PREFIX) :] not in outcomes
        ]
        for outcome in sorted({*outcomes, *stale}):
            collect_one(
                OUTCOME_FIGURE_PREFIX + outcome,
                f"Matters closed ({outcome})",
                outcomes.get(outcome, 0),
            )
        helpers.audit(
            conn,
            actor,
            "annual.collect_figures",
            "annual_reports",
            report_id,
            f"figures={len(collected)}",
        )
        return {
            "report_id": report_id,
            "period_start": start,
            "period_end": end,
            "collected": collected,
            "skipped_verified": skipped_verified,
        }


def _approved_outcomes(report_id: int, report: Record, live: dict[str, int]) -> dict[str, int]:
    """The breakdown an approved pack may show.

    Saved outcome figures are the approved breakdown; a live recount
    is only trusted for a report approved before breakdowns were
    saved, and only while it still adds up to the approved figure.
    Anything else would export a pack contradicting its own
    approved total, so it refuses until reviewed.
    """
    figures = report["figures"]
    headline = next((int(f["value"]) for f in figures if f["key"] == "matters_closed"), None)
    saved_rows = [f for f in figures if str(f["key"]).startswith(OUTCOME_FIGURE_PREFIX)]
    saved = {
        str(f["key"])[len(OUTCOME_FIGURE_PREFIX) :]: int(f["value"])
        for f in saved_rows
        if int(f["value"]) > 0
    }
    total = sum(int(f["value"]) for f in saved_rows) if saved_rows else sum(live.values())
    if saved_rows and total == headline:
        return saved
    if not saved_rows and headline == total:
        return live
    if not saved_rows and headline is None and not live:
        return {}
    remedy = (
        "cancel the approval and review the figures before export"
        if report["status"] == "approved"
        else "review the published figures before export"
    )
    figure_text = str(headline) if headline is not None else "missing"
    raise RuleError(
        f"annual report {report_id} is {report['status']} with matters_closed"
        f" figure {figure_text} but its outcome breakdown totals {total}; {remedy}"
    )


def data_pack(store: Store, report_id: int) -> Record:
    report = report_detail(store.conn, report_id)
    start, end = str(report["period_start"]), str(report["period_end"])
    matters_by_area = helpers.group_counts(
        store.conn, "issue_area", "matters WHERE opened_on BETWEEN ? AND ?", (start, end)
    )
    outcomes = _closed_by_outcome(store.conn, start, end)
    if report["status"] in ("approved", "published"):
        outcomes = _approved_outcomes(report_id, report, outcomes)
    return {
        "report": {
            key: report[key]
            for key in tuple(
                "id year title period_start period_end status summary approved_on "
                "published_on".split()
            )
        },
        "readiness": report["readiness"],
        "sections": report["sections"],
        "figures": report["figures"],
        "matters_opened_by_issue_area": matters_by_area,
        "matters_closed_by_outcome": outcomes,
        "involvement_totals": involvement_actions.involvement_report(
            store, as_of=end, unanswered_target_days=None
        )["totals"],
        "recruitment": {
            key: recruitment_checks.recruitment_report(store, as_of=end, stale_target_days=None)[
                key
            ]
            for key in ("funnel_by_stage", "conversion_pct", "median_days_to_acceptance")
        },
        "records": records_log.records_report(store, as_of=end)["destruction_log"],
        "impact_totals": impact.impact_report(store)["totals"],
    }


def render_markdown(pack: Record) -> str:
    report = pack["report"]
    lines = [
        f"# {report['title']}",
        "",
        f"Period: {report['period_start']} to {report['period_end']}  ",
        f"Status: {report['status']}",
        "",
    ]
    if report["summary"]:
        lines += [str(report["summary"]), ""]
    lines += ["## Key figures", "", "| Figure | Value | Source | Verified |", "|---|---:|---|---|"]
    for figure in pack["figures"]:
        lines.append(
            f"| {figure['label']} | {figure['value']} | {figure['source']} |"
            f" {figure['verified_on'] or 'no'} |"
        )
    lines += ["", "## Matters opened by issue area", ""]
    for area, count in sorted(pack["matters_opened_by_issue_area"].items()):
        lines.append(f"- {area}: {count}")
    lines += ["", "## Matters closed by outcome", ""]
    for outcome, count in sorted(pack["matters_closed_by_outcome"].items()):
        lines.append(f"- {outcome}: {count}")
    for section in pack["sections"]:
        lines += ["", f"## {section['title']}", "", str(section["body"])]
    return "\n".join(lines) + "\n"


def write_pack(
    store: Store, report_id: int, path: str | Path, *, format: str = "markdown"
) -> Record:
    format = validation.require_choice(format, "format", ("markdown", "json"))
    pack = data_pack(store, report_id)
    text = (
        render_markdown(pack)
        if format == "markdown"
        else json.dumps(pack, indent=2, ensure_ascii=False, default=str) + "\n"
    )
    target = Path(path)
    fd = helpers.open_private_file(target)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return {"path": str(target), "format": format, "bytes": len(text.encode())}


def annual_overview(store: Store, *, as_of: object = None, clinic_timezone: str = "") -> Record:
    settings.clinic_zone(clinic_timezone)
    day = (
        validation.parse_date(as_of, "as_of")
        if as_of is not None
        else settings.clinic_today(clinic_timezone)
    )
    reports = list_reports(store)
    return {
        "as_of": day.isoformat(),
        "reports": [
            {
                "id": r["id"],
                "year": r["year"],
                "title": r["title"],
                "status": r["status"],
                "readiness_pct": r["readiness"]["readiness_pct"],
                "publication_target_on": r["publication_target_on"],
                "publication_overdue": bool(
                    r["status"] != "published"
                    and r["publication_target_on"]
                    and r["publication_target_on"] < day.isoformat()
                ),
            }
            for r in reports
        ],
        "unpublished": sum(1 for r in reports if r["status"] != "published"),
    }
