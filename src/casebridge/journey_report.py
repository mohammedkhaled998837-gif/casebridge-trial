"""Client journey friction, wait and derived-duration reporting."""

from datetime import date

from . import helpers, listing
from .audit_tail import audit_row
from .entries import Record
from .errors import ConflictError
from .journey import list_maps
from .store import Store


def _mean(values: list[int]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _journey_report_body(store: Store, day: date) -> Record:
    conn = store.conn
    maps = list_maps(store)
    # A past-day report counts only what had happened by that day: a
    # touchpoint, matter opening or matter closing dated after the
    # report day belongs to its own month, not this one.
    touchpoints = helpers.select_rows(
        conn, "journey_touchpoints WHERE occurred_on <= ?", (day.isoformat(),)
    )
    by_stage: dict[str, Record] = {}
    for touch in touchpoints:
        bucket = by_stage.setdefault(
            str(touch["stage_name"]),
            {"stage_name": touch["stage_name"], "touchpoints": 0, "waits": [], "frictions": []},
        )
        bucket["touchpoints"] += 1
        bucket["waits"].append(int(touch["wait_days"]))
        if touch["friction_score"] is not None:
            bucket["frictions"].append(int(touch["friction_score"]))
    stage_rows = [
        {
            "stage_name": bucket["stage_name"],
            "touchpoints": bucket["touchpoints"],
            "mean_wait_days": _mean(bucket["waits"]),
            "max_wait_days": max(bucket["waits"]) if bucket["waits"] else None,
            "mean_friction": (
                round(sum(bucket["frictions"]) / len(bucket["frictions"]), 2)
                if bucket["frictions"]
                else None
            ),
            "high_friction": sum(1 for f in bucket["frictions"] if f >= 4),
        }
        for bucket in sorted(by_stage.values(), key=lambda b: str(b["stage_name"]))
    ]
    # Derived durations from operational records already held.
    intake_to_matter: list[int] = []
    for row in helpers.query_dicts(
        conn,
        "SELECT i.received_on, m.opened_on FROM matters m JOIN intakes i ON i.id = m.intake_id"
        " WHERE m.opened_on <= ?",
        (day.isoformat(),),
    ):
        intake_to_matter.append(
            (
                date.fromisoformat(str(row["opened_on"]))
                - date.fromisoformat(str(row["received_on"]))
            ).days
        )
    matter_durations: list[int] = []
    for row in helpers.query_dicts(
        conn,
        "SELECT opened_on, closed_on FROM matters WHERE closed_on IS NOT NULL AND closed_on <= ?",
        (day.isoformat(),),
    ):
        matter_durations.append(
            (
                date.fromisoformat(str(row["closed_on"]))
                - date.fromisoformat(str(row["opened_on"]))
            ).days
        )
    pain = helpers.select_rows(conn, "journey_pain_points ORDER BY id")
    overdue_pain = [
        p
        for p in pain
        if p["status"] in ("open", "in_progress")
        and p["due_on"]
        and str(p["due_on"]) < day.isoformat()
    ]
    review_overdue = [
        m
        for m in maps
        if m["status"] == "active" and m["review_on"] and str(m["review_on"]) < day.isoformat()
    ]
    return {
        "as_of": day.isoformat(),
        "totals": {
            "maps": len(maps),
            "active_maps": sum(1 for m in maps if m["status"] == "active"),
            "touchpoints": len(touchpoints),
            "people_with_touchpoints": len({int(t["person_id"]) for t in touchpoints}),
            "open_pain_points": sum(1 for p in pain if p["status"] in ("open", "in_progress")),
            "resolved_pain_points": sum(1 for p in pain if p["status"] == "resolved"),
        },
        "by_stage": stage_rows,
        "derived": {
            "mean_days_intake_to_matter": _mean(intake_to_matter),
            "intakes_opened_as_matters": len(intake_to_matter),
            "mean_days_matter_open_to_close": _mean(matter_durations),
            "closed_matters": len(matter_durations),
        },
        "overdue_pain_points": overdue_pain,
        "maps_review_overdue": review_overdue,
        "worst_friction_stages": sorted(
            [s for s in stage_rows if s["mean_friction"] is not None],
            key=lambda s: float(str(s["mean_friction"])),
            reverse=True,
        )[:5],
    }


journey_report = listing.report_maker(_journey_report_body)


def clone_map(store: Store, actor: str, map_id: object, *, name: object) -> Record:
    """Copy a journey map and its stages as a new draft for revision."""
    actor, name_v = helpers.actor_text(actor, name, "name", 200)
    with store.write() as conn:
        source = helpers.get_row(conn, "journey_maps", map_id)
        clash = conn.execute(
            "SELECT id FROM journey_maps WHERE lower(name) = lower(?)", (name_v,)
        ).fetchone()
        if clash is not None:
            raise ConflictError(f"journey map '{name_v}' already exists")
        now = helpers.now_iso()
        cursor = conn.execute(
            "INSERT INTO journey_maps (name, persona, issue_area, owner_staff_id, review_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                name_v,
                source["persona"],
                source["issue_area"],
                source["owner_staff_id"],
                source["review_on"],
                now,
                now,
            ),
        )
        new_id = helpers.last_id(cursor)
        for stage in helpers.query_dicts(
            conn, "SELECT * FROM journey_stages WHERE map_id = ? ORDER BY position", (map_id,)
        ):
            conn.execute(
                "INSERT INTO journey_stages (map_id, position, name, channel, target_days,"
                " owner_role, success_criteria, friction_risks, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    new_id,
                    stage["position"],
                    stage["name"],
                    stage["channel"],
                    stage["target_days"],
                    stage["owner_role"],
                    stage["success_criteria"],
                    stage["friction_risks"],
                    now,
                    now,
                ),
            )
        return audit_row(
            conn, actor, "journey.map_cloned", "journey_maps", new_id, f"from {map_id}"
        )
