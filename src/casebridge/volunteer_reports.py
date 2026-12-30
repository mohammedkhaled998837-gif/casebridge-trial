"""Volunteer readiness, hours and coverage reporting."""

from datetime import date, timedelta

from . import entries, helpers, validation
from .store import Store
from .volunteer_training import list_trainings
from .volunteers import list_volunteers


def volunteer_report(
    store: Store,
    *,
    as_of: object = None,
    since: object = None,
    window_days: int = 90,
    expiring_within_days: int = 60,
) -> entries.Record:
    """Pipeline counts, readiness gaps, supervision and hours posture."""
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    since_day = (
        validation.parse_date(since, "since")
        if since is not None
        else day - timedelta(days=window_days)
    )
    volunteers = list_volunteers(store, as_of=day)
    by_status = helpers.group_entries(volunteers, "status")
    active = entries.select(volunteers, "status=active")
    expiring = list_trainings(
        store,
        status="completed",
        expiring_before=day + timedelta(days=expiring_within_days),
        as_of=day,
    )
    period = store.conn.execute(
        "SELECT COALESCE(SUM(minutes), 0) AS minutes, COUNT(DISTINCT volunteer_id) AS people"
        " FROM volunteer_hours WHERE worked_on BETWEEN ? AND ?",
        (since_day.isoformat(), day.isoformat()),
    ).fetchone()
    by_programme = helpers.rows_dict(
        store.conn.execute(
            "SELECT p.id AS programme_id, p.name, SUM(h.minutes) AS minutes"
            " FROM volunteer_hours h JOIN programmes p ON p.id = h.programme_id"
            " WHERE h.worked_on BETWEEN ? AND ? GROUP BY p.id ORDER BY minutes DESC",
            (since_day.isoformat(), day.isoformat()),
        ).fetchall()
    )
    for row in by_programme:
        row["hours"] = round(int(row["minutes"]) / 60, 2)
    return {
        "as_of": day.isoformat(),
        "since": since_day.isoformat(),
        "by_status": by_status,
        "active_volunteers": len(active),
        "active_without_current_training": [
            {"id": v["id"], "full_name": v["full_name"], "missing": v["training"]["missing"]}
            for v in active
            if not v["training"]["ready"]
        ],
        "supervision_overdue": [
            {"id": v["id"], "full_name": v["full_name"], "due_on": v["supervision_due_on"]}
            for v in volunteers
            if v["supervision_overdue"]
        ],
        "active_without_supervision": [
            {"id": v["id"], "full_name": v["full_name"]}
            for v in active
            if v["last_supervision"] is None
        ],
        "training_expiring_60d": [
            helpers.project(t, "volunteer_id full_name kind expires_on expired")
            for t in expiring
            if t["volunteer_status"] in ("training", "active", "paused")
        ],
        "hours_in_period": round(int(period["minutes"]) / 60, 2),
        "volunteers_in_period": int(period["people"]),
        "hours_by_programme": by_programme,
        "pipeline_waiting_days": {
            v["id"]: (day - date.fromisoformat(v["applied_on"])).days
            for v in volunteers
            if v["status"] in ("applicant", "screening", "training")
        },
    }


def coverage_report(store: Store, *, as_of: object = None) -> entries.Record:
    """Active-volunteer coverage by skill and language, plus
    supervisor caseloads, so coordinators can see gaps before a
    clinic session is staffed on hope."""
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    active = [v for v in list_volunteers(store, as_of=day) if v["status"] == "active"]
    ready = [v for v in active if v["training"]["ready"]]
    by_skill: dict[str, dict[str, int]] = {}
    for area in validation.ISSUE_AREAS:
        by_skill[area] = {
            "active": sum(1 for v in active if area in v["skill_list"]),
            "ready": sum(1 for v in ready if area in v["skill_list"]),
        }
    languages = sorted({lang for v in active for lang in v["language_list"]})
    by_language = {
        lang: {
            "active": sum(1 for v in active if lang in v["language_list"]),
            "ready": sum(1 for v in ready if lang in v["language_list"]),
        }
        for lang in languages
    }
    caseload_rows = helpers.rows_dict(
        store.conn.execute(
            "SELECT s.id AS supervisor_id, s.name AS supervisor_name,"
            " COUNT(v.id) AS volunteers,"
            " SUM(CASE WHEN v.status = 'active' THEN 1 ELSE 0 END) AS active_volunteers"
            " FROM staff s JOIN volunteers v ON v.supervisor_id = s.id"
            " WHERE v.status NOT IN ('exited', 'rejected')"
            " GROUP BY s.id ORDER BY volunteers DESC, s.id"
        ).fetchall()
    )
    return {
        "as_of": day.isoformat(),
        "active_volunteers": len(active),
        "ready_volunteers": len(ready),
        "by_skill": by_skill,
        "skills_without_ready_cover": [
            area for area, counts in by_skill.items() if counts["ready"] == 0
        ],
        "by_language": by_language,
        "supervisor_caseloads": caseload_rows,
        "weekly_hours_capacity": entries.total(ready, "hours_per_week"),
    }
