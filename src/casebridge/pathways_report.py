"""Referral pathway gap, timeliness and deviation reporting."""

from datetime import date

from . import entries, helpers, listing, validation
from .errors import ConflictError
from .pathways import list_pathways
from .store import Store


def _present_use_as_of(use: entries.Record, day: date) -> entries.Record:
    """A use as it stood on ``day``.

    A use completed or abandoned after the day was still in progress
    on it, so its later outcome and deviation have not happened in
    that day's report. A deviation recorded on a use that is still
    open carries no day of its own, so it stays as recorded; no day
    is invented for it.
    """
    presented = dict(use)
    completed_on = presented.get("completed_on")
    if completed_on and str(completed_on) > day.isoformat():
        presented["status"] = "in_progress"
        presented["completed_on"] = None
        presented["outcome"] = ""
        presented["deviation_reason"] = ""
    return presented


def _pathway_report_body(store: Store, day: date) -> entries.Record:
    conn = store.conn
    pathways = list_pathways(store)
    # Uses are dated (started_on, and completed_on for a completed or
    # abandoned use), so the report stands on its day for them: a use
    # started after the day is absent and one finished after the day
    # was still in progress on it. Pathway status and partner steps
    # carry no transition day, so they stay as recorded.
    uses = [
        _present_use_as_of(use, day)
        for use in helpers.select_rows(conn, "pathway_uses ORDER BY id")
        if str(use["started_on"]) <= day.isoformat()
    ]
    active_issues = {str(p["issue_area"]) for p in pathways if p["status"] == "active"}
    uncovered = [issue for issue in validation.ISSUE_AREAS if issue not in active_issues]
    review_overdue = [
        p
        for p in pathways
        if p["status"] == "active" and p["review_on"] and str(p["review_on"]) < day.isoformat()
    ]
    partner_ids_on_pathways = {
        int(r["partner_id"])
        for r in conn.execute(
            "SELECT DISTINCT partner_id FROM referral_pathway_steps WHERE partner_id IS NOT NULL"
        ).fetchall()
    }
    partners = helpers.select_rows(conn, "partners WHERE active = 1")
    partners_not_on_pathway = [p for p in partners if int(p["id"]) not in partner_ids_on_pathways]
    completed = helpers.matching(uses, "status", "completed")
    durations = [
        (date.fromisoformat(str(u["completed_on"])) - date.fromisoformat(str(u["started_on"]))).days
        for u in completed
        if u["completed_on"]
    ]
    deviations = [u for u in uses if u["deviation_reason"]]
    stale_in_progress = [
        u
        for u in uses
        if u["status"] == "in_progress" and entries.days_since(u, "started_on", day) > 90
    ]
    by_pathway: list[entries.Record] = []
    for pathway in pathways:
        own = [u for u in uses if int(u["pathway_id"]) == int(pathway["id"])]
        own_completed = helpers.matching(own, "status", "completed")
        own_durations = [
            (
                date.fromisoformat(str(u["completed_on"]))
                - date.fromisoformat(str(u["started_on"]))
            ).days
            for u in own_completed
            if u["completed_on"]
        ]
        by_pathway.append(
            {
                "pathway_id": pathway["id"],
                "name": pathway["name"],
                "issue_area": pathway["issue_area"],
                "status": pathway["status"],
                "uses": len(own),
                "completed": len(own_completed),
                "in_progress": sum(1 for u in own if u["status"] == "in_progress"),
                "abandoned": sum(1 for u in own if u["status"] == "abandoned"),
                "deviations": sum(1 for u in own if u["deviation_reason"]),
                "mean_days": (
                    round(sum(own_durations) / len(own_durations), 1) if own_durations else None
                ),
                "within_target_pct": (
                    entries.percent(
                        sum(1 for d in own_durations if d <= int(pathway["target_days"])),
                        len(own_durations),
                        digits=1,
                    )
                ),
            }
        )
    return {
        "as_of": day.isoformat(),
        "totals": {
            "pathways": len(pathways),
            "active": sum(1 for p in pathways if p["status"] == "active"),
            "uses": len(uses),
            "completed": len(completed),
            "in_progress": sum(1 for u in uses if u["status"] == "in_progress"),
            "deviations": len(deviations),
        },
        "mean_completion_days": round(sum(durations) / len(durations), 1) if durations else None,
        "uncovered_issue_areas": uncovered,
        "review_overdue": review_overdue,
        "partners_not_on_any_pathway": partners_not_on_pathway,
        "stale_in_progress": stale_in_progress,
        "by_pathway": by_pathway,
    }


pathway_report = listing.report_maker(_pathway_report_body)


def clone_pathway(store: Store, actor: str, pathway_id: object, *, name: object) -> entries.Record:
    """Copy a pathway and its steps as a new draft for revision."""
    actor, name_v = helpers.actor_text(actor, name, "name", 200)
    with store.write() as conn:
        source = helpers.get_row(conn, "referral_pathways", pathway_id)
        clash = helpers.first_row(
            conn, "SELECT id FROM referral_pathways WHERE lower(name) = lower(?)", (name_v,)
        )
        if clash is not None:
            raise ConflictError(f"referral pathway '{name_v}' already exists")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO referral_pathways (name, issue_area, entry_point, description,"
            " owner_staff_id, target_days, review_on, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                name_v,
                source["issue_area"],
                source["entry_point"],
                source["description"],
                source["owner_staff_id"],
                source["target_days"],
                source["review_on"],
                now,
                now,
            ),
        )
        new_id = helpers.last_id(cursor)
        for step in conn.execute(
            "SELECT * FROM referral_pathway_steps WHERE pathway_id = ? ORDER BY position",
            (pathway_id,),
        ).fetchall():
            conn.execute(
                "INSERT INTO referral_pathway_steps (pathway_id, position, step_kind, title,"
                " partner_id, responsible, expected_days, eligibility_note, handoff_method,"
                " required_documents, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    new_id,
                    step["position"],
                    step["step_kind"],
                    step["title"],
                    step["partner_id"],
                    step["responsible"],
                    step["expected_days"],
                    step["eligibility_note"],
                    step["handoff_method"],
                    step["required_documents"],
                    now,
                    now,
                ),
            )
        helpers.audit(
            conn, actor, "pathway.cloned", "referral_pathways", new_id, f"from {pathway_id}"
        )
        return helpers.row_dict(helpers.get_row(conn, "referral_pathways", new_id))
