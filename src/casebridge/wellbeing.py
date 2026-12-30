"""Staff wellbeing check-ins and caseload balancing.

Check-ins are a support signal, never performance data: reports
aggregate with small-cell suppression and never expose notes.
Caseload load compares open matters (priority-weighted) with each
staff member's capacity; a review proposes transfers from
overloaded staff to colleagues with headroom, and applying an
action re-checks capacity before moving the matter lead.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Record
from .errors import RuleError, StateError
from .settings import UserChoiceSettings
from .store import Store


def record_checkin(
    store: Store,
    actor: str,
    *,
    staff_id: int,
    energy: int,
    workload: int,
    support: int,
    checked_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    scores = {
        name: validation.require_int(value, name, minimum=1, maximum=5)
        for name, value in (("energy", energy), ("workload", workload), ("support", support))
    }
    when = validation.require_not_future(
        validation.parse_date(checked_on, "checked_on") if checked_on is not None else date.today(),
        "checked_on",
    )
    with store.write() as conn:
        staff = helpers.get_row(conn, "staff", staff_id)
        if not staff["active"]:
            raise StateError(f"staff {staff_id} is inactive")
        duplicate = conn.execute(
            "SELECT id FROM wellbeing_checkins WHERE staff_id = ? AND checked_on = ?",
            (staff_id, when.isoformat()),
        ).fetchone()
        if duplicate:
            raise RuleError(f"staff {staff_id} already checked in on {when.isoformat()}")
        cur = conn.execute(
            "INSERT INTO wellbeing_checkins (staff_id, checked_on, energy, workload,"
            " support, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                staff_id,
                when.isoformat(),
                scores["energy"],
                scores["workload"],
                scores["support"],
                validation.optional_text(note, "note"),
                helpers.now_iso(),
            ),
        )
        checkin_id = helpers.last_id(cur)
        helpers.audit(
            conn, actor, "wellbeing.checkin", "wellbeing_checkins", checkin_id, str(staff_id)
        )
        row = helpers.row_dict(helpers.get_row(conn, "wellbeing_checkins", checkin_id))
        row.pop("note", None)
        return row


def caseload_load(
    store: Store,
    *,
    priority_emergency_weight: int,
    priority_high_weight: int,
    priority_normal_weight: int,
    priority_low_weight: int,
) -> list[Record]:
    """Weighted load from the clinic's own stated priority weights."""
    weights = {
        "emergency": validation.require_int(
            priority_emergency_weight, "priority_emergency_weight", minimum=0, maximum=1000
        ),
        "high": validation.require_int(
            priority_high_weight, "priority_high_weight", minimum=0, maximum=1000
        ),
        "normal": validation.require_int(
            priority_normal_weight, "priority_normal_weight", minimum=0, maximum=1000
        ),
        "low": validation.require_int(
            priority_low_weight, "priority_low_weight", minimum=0, maximum=1000
        ),
    }
    return _caseload(store, weights)


def caseload_counts(store: Store) -> list[Record]:
    """Unweighted open-matter counts; no priority weight is assumed."""
    return _caseload(store, None)


def _caseload(store: Store, weights: dict[str, int] | None) -> list[Record]:
    staff_rows = store.conn.execute(
        "SELECT * FROM staff WHERE active = 1 ORDER BY name, id"
    ).fetchall()
    result = []
    for staff in staff_rows:
        by_priority = helpers.group_counts(
            store.conn,
            "priority",
            "matters WHERE lead_staff_id = ? AND status != 'closed'",
            (staff["id"],),
        )
        open_count = sum(by_priority.values())
        weighted = (
            sum(weights.get(p, 0) * n for p, n in by_priority.items())
            if weights is not None
            else None
        )
        capacity = int(staff["capacity"])
        load_pct = round(open_count / capacity * 100, 1) if capacity else None
        result.append(
            {
                "staff_id": int(staff["id"]),
                "name": staff["name"],
                "role": staff["role"],
                "capacity": capacity,
                "open_matters": open_count,
                "weighted_load": weighted,
                "by_priority": by_priority,
                "load_pct": load_pct,
                "headroom": capacity - open_count,
                "status": (
                    "overloaded"
                    if load_pct is not None and load_pct > 100
                    else "full"
                    if load_pct == 100
                    else "available"
                ),
            }
        )
    return sorted(result, key=lambda r: (-(r["load_pct"] or 0), r["name"]))


def wellbeing_report(
    store: Store,
    *,
    as_of: object = None,
    days: int,
    choices: UserChoiceSettings,
    priority_emergency_weight: int,
    priority_high_weight: int,
    priority_normal_weight: int,
    priority_low_weight: int,
) -> Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    days = validation.require_int(days, "days", minimum=1, maximum=365)
    since = day - timedelta(days=days - 1)
    rows = store.conn.execute(
        "SELECT * FROM wellbeing_checkins WHERE checked_on BETWEEN ? AND ? ORDER BY checked_on, id",
        (since.isoformat(), day.isoformat()),
    ).fetchall()
    staff_seen = {int(row["staff_id"]) for row in rows}
    suppressed = len(staff_seen) < choices.small_cell_threshold
    averages: dict[str, float | None] = {"energy": None, "workload": None, "support": None}
    if rows and not suppressed:
        for field in averages:
            averages[field] = round(sum(int(row[field]) for row in rows) / len(rows), 2)
    low_energy = sum(1 for row in rows if int(row["energy"]) <= 2)
    high_workload = sum(1 for row in rows if int(row["workload"]) >= 4)
    load = caseload_load(
        store,
        priority_emergency_weight=priority_emergency_weight,
        priority_high_weight=priority_high_weight,
        priority_normal_weight=priority_normal_weight,
        priority_low_weight=priority_low_weight,
    )
    return {
        "as_of": day.isoformat(),
        "window_days": days,
        "checkins": len(rows),
        "staff_checking_in": len(staff_seen),
        "suppressed": suppressed,
        "averages": averages,
        "low_energy_checkins": None if suppressed else low_energy,
        "high_workload_checkins": None if suppressed else high_workload,
        "caseload": load,
        "overloaded_staff": [r["staff_id"] for r in load if r["status"] == "overloaded"],
    }


def start_review(
    store: Store,
    actor: str,
    *,
    reviewer_staff_id: int | None = None,
    reviewed_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    when = validation.require_not_future(
        validation.parse_date(reviewed_on, "reviewed_on")
        if reviewed_on is not None
        else date.today(),
        "reviewed_on",
    )
    with store.write() as conn:
        helpers.check_ref(conn, "staff", reviewer_staff_id)
        review_id = helpers.insert_fields(
            conn,
            "caseload_reviews",
            reviewed_on=when.isoformat(),
            reviewer_staff_id=reviewer_staff_id,
            note=validation.optional_text(note, "note"),
        )
        helpers.audit(conn, actor, "caseload.review_start", "caseload_reviews", review_id, "")
        return helpers.row_dict(helpers.get_row(conn, "caseload_reviews", review_id))


def propose_transfers(store: Store, actor: str, review_id: int) -> Record:
    """Propose moving lowest-priority matters off overloaded staff.

    Deterministic: overloaded staff in load order, their matters
    lowest priority then newest first, recipients with most
    headroom first, preferring recipients who speak the client's
    language. Proposals only; nothing moves until applied.
    """
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        review = helpers.get_row(conn, "caseload_reviews", review_id)
        if review["status"] != "open":
            raise StateError(f"review {review_id} is {review['status']}")
        load = caseload_counts(store)
        headroom = {r["staff_id"]: r["headroom"] for r in load}
        languages = {
            int(row["id"]): set(str(row["languages"]).split(","))
            for row in conn.execute("SELECT id, languages FROM staff WHERE active = 1")
        }
        proposed = []
        for entry in load:
            excess = entry["open_matters"] - entry["capacity"]
            if excess <= 0:
                continue
            matters = conn.execute(
                "SELECT m.id, p.language FROM matters m"
                " JOIN persons p ON p.id = m.person_id"
                " WHERE m.lead_staff_id = ? AND m.status != 'closed'"
                " ORDER BY CASE m.priority WHEN 'low' THEN 0 WHEN 'normal' THEN 1"
                " WHEN 'high' THEN 2 ELSE 3 END, m.opened_on DESC, m.id DESC LIMIT ?",
                (entry["staff_id"], excess),
            ).fetchall()
            for matter in matters:
                recipients = [sid for sid, room in headroom.items() if room > 0]
                if not recipients:
                    break
                recipient = max(
                    recipients,
                    key=lambda sid: (
                        matter["language"] in languages.get(sid, set()),
                        headroom[sid],
                        -sid,
                    ),
                )
                already = conn.execute(
                    "SELECT id FROM caseload_actions WHERE review_id = ? AND matter_id = ?"
                    " AND status = 'proposed'",
                    (review_id, matter["id"]),
                ).fetchone()
                if already:
                    continue
                cur = conn.execute(
                    "INSERT INTO caseload_actions (review_id, matter_id, from_staff_id,"
                    " to_staff_id, reason, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        review_id,
                        matter["id"],
                        entry["staff_id"],
                        recipient,
                        f"load {entry['load_pct']}% over capacity",
                        helpers.now_iso(),
                        helpers.now_iso(),
                    ),
                )
                headroom[recipient] -= 1
                proposed.append(
                    helpers.row_dict(
                        helpers.get_row(conn, "caseload_actions", helpers.last_id(cur))
                    )
                )
        helpers.audit(
            conn, actor, "caseload.propose", "caseload_reviews", review_id, str(len(proposed))
        )
        return {"review_id": review_id, "proposed": proposed, "count": len(proposed)}


def decide_action(
    store: Store, actor: str, action_id: int, *, apply: bool, on: object = None
) -> Record:
    actor = helpers.require_actor(actor)
    when = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        action = helpers.get_row(conn, "caseload_actions", action_id)
        if action["status"] != "proposed":
            raise StateError(f"action {action_id} is already {action['status']}")
        if apply:
            matter = helpers.get_row(conn, "matters", int(action["matter_id"]))
            if matter["status"] == "closed":
                raise StateError(f"matter {matter['id']} is closed")
            recipient = helpers.get_row(conn, "staff", int(action["to_staff_id"]))
            if not recipient["active"]:
                raise StateError(f"staff {recipient['id']} is inactive")
            open_count = conn.execute(
                "SELECT COUNT(*) FROM matters WHERE lead_staff_id = ? AND status != 'closed'",
                (recipient["id"],),
            ).fetchone()[0]
            if matter["lead_staff_id"] != recipient["id"] and open_count >= recipient["capacity"]:
                raise RuleError(
                    f"staff {recipient['id']} is now at capacity"
                    f" ({open_count}/{recipient['capacity']})"
                )
            helpers.update_fields(conn, "matters", matter["id"], lead_staff_id=recipient["id"])
            status = "applied"
        else:
            status = "rejected"
        helpers.update_fields(
            conn, "caseload_actions", action_id, status=status, completed_on=when.isoformat()
        )
        helpers.audit(conn, actor, f"caseload.action_{status}", "caseload_actions", action_id, "")
        return helpers.row_dict(helpers.get_row(conn, "caseload_actions", action_id))


def complete_review(store: Store, actor: str, review_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        review = helpers.get_row(conn, "caseload_reviews", review_id)
        if review["status"] != "open":
            raise StateError(f"review {review_id} is already {review['status']}")
        pending = conn.execute(
            "SELECT COUNT(*) FROM caseload_actions WHERE review_id = ? AND status = 'proposed'",
            (review_id,),
        ).fetchone()[0]
        if pending:
            raise RuleError(f"{pending} proposed action(s) still undecided")
        helpers.update_fields(conn, "caseload_reviews", review_id, status="completed")
        helpers.audit(conn, actor, "caseload.review_complete", "caseload_reviews", review_id, "")
        return review_detail(store, review_id)


def review_detail(store: Store, review_id: int) -> Record:
    review = helpers.row_dict(helpers.get_row(store.conn, "caseload_reviews", review_id))
    actions = store.conn.execute(
        "SELECT * FROM caseload_actions WHERE review_id = ? ORDER BY id", (review_id,)
    ).fetchall()
    review["actions"] = helpers.rows_dict(actions)
    return review


list_reviews = listing.row_lister("caseload_reviews|reviewed_on DESC, id DESC|", "*")


def staff_trend(store: Store, staff_id: int, *, limit: int = 8) -> Record:
    """One member's recent check-in scores (never notes) and direction."""
    limit = validation.require_int(limit, "limit", minimum=1, maximum=52)
    staff = helpers.row_dict(helpers.get_row(store.conn, "staff", staff_id))
    rows = store.conn.execute(
        "SELECT checked_on, energy, workload, support FROM wellbeing_checkins"
        " WHERE staff_id = ? ORDER BY checked_on DESC, id DESC LIMIT ?",
        (staff_id, limit),
    ).fetchall()
    history = [dict(row) for row in reversed(rows)]
    direction = "insufficient_data"
    if len(history) >= 2:
        delta = history[-1]["energy"] - history[0]["energy"]
        direction = "improving" if delta > 0 else "declining" if delta < 0 else "stable"
    return {
        "staff_id": staff_id,
        "name": staff["name"],
        "checkins": history,
        "energy_direction": direction,
        "latest": history[-1] if history else None,
    }
