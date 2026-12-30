"""Recurring deadline rules and occurrence chains.

A rule describes a repeating administrative deadline on a matter
(monthly status check, quarterly filing, weekly document chase).
Occurrences are ordinary deadline rows linked by ``rule_id`` and a
1-based ``occurrence`` index, with ``parent_deadline_id`` pointing at
the previous link in the chain. Resolving an occurrence as done (or
missed/waived with its required note) spawns the next occurrence on
the rule's cadence — anchored to the previous due date, not the
completion date, so late work does not silently drift the schedule.

Generation is idempotent: the unique (rule_id, occurrence) index and
existence checks mean re-running generation, or resolving twice,
never creates duplicates. Rules end by date, by occurrence cap, or
when staff end them; a closed matter stops its rules, and reopening
it generates the one next occurrence a resolution while closed
skipped.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError
from .store import Store

RULE_STATUSES = validation.ACTIVE_PAUSED_ENDED


def occurrence_due(anchor: date, interval_days: int, occurrence: int) -> date:
    """Due date of a 1-based occurrence on a fixed cadence."""
    return anchor + timedelta(days=interval_days * (occurrence - 1))


def _within_limits(rule: entries.Row, occurrence: int, due: date) -> bool:
    if rule["max_occurrences"] is not None and occurrence > rule["max_occurrences"]:
        return False
    return not (rule["end_on"] and due.isoformat() > rule["end_on"])


def _spawn_occurrence(
    conn: entries.Conn,
    actor: str,
    rule: entries.Row,
    occurrence: int,
    parent_deadline_id: int | None,
) -> entries.Record | None:
    """Insert one occurrence if limits allow and it does not exist yet."""
    anchor = date.fromisoformat(rule["anchor_on"])
    due = occurrence_due(anchor, int(rule["interval_days"]), occurrence)
    if not _within_limits(rule, occurrence, due):
        return None
    existing = conn.execute(
        "SELECT id FROM deadlines WHERE rule_id = ? AND occurrence = ?", (rule["id"], occurrence)
    ).fetchone()
    if existing is not None:
        return helpers.row_dict(helpers.get_row(conn, "deadlines", int(existing["id"])))
    cur = conn.execute(
        "INSERT INTO deadlines (matter_id, title, kind, due_on, owner_id, created_at,"
        " rule_id, occurrence, parent_deadline_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            rule["matter_id"],
            rule["title"],
            rule["kind"],
            due.isoformat(),
            rule["owner_id"],
            helpers.now_iso(),
            rule["id"],
            occurrence,
            parent_deadline_id,
        ),
    )
    deadline_id = helpers.last_id(cur)
    helpers.audit(
        conn,
        actor,
        "deadline_rule.spawn",
        "deadlines",
        deadline_id,
        f"rule={rule['id']} occurrence={occurrence} due={due.isoformat()}",
    )
    return helpers.row_dict(helpers.get_row(conn, "deadlines", deadline_id))


def _rule_detail(conn: entries.Conn, rule_id: int) -> entries.Record:
    rule = helpers.row_dict(helpers.get_row(conn, "deadline_rules", rule_id))
    occurrences = helpers.select_rows(
        conn, "deadlines WHERE rule_id = ? ORDER BY occurrence", (rule_id,)
    )
    rule["occurrences"] = occurrences
    rule["occurrences_created"] = len(occurrences)
    pending = entries.select(occurrences, "status=pending")
    rule["next_due_on"] = pending[0]["due_on"] if pending else None
    return rule


def create_rule(
    store: Store,
    actor: str,
    *,
    matter_id: int,
    title: str,
    kind: str,
    interval_days: int,
    anchor_on: object,
    end_on: object = None,
    max_occurrences: int | None = None,
    owner_id: int | None = None,
) -> entries.Record:
    """Create a recurring rule and spawn its first occurrence."""
    actor, title = helpers.actor_text(actor, title, "title")
    kind = validation.require_choice(kind, "kind", validation.DEADLINE_KINDS)
    interval_days = validation.require_int(interval_days, "interval_days", minimum=1, maximum=3650)
    anchor = validation.parse_date(anchor_on, "anchor_on")
    end = validation.parse_date(end_on, "end_on") if end_on is not None else None
    if end is not None and end < anchor:
        raise RuleError("end_on cannot be before anchor_on")
    if max_occurrences is not None:
        max_occurrences = validation.require_int(
            max_occurrences, "max_occurrences", minimum=1, maximum=1000
        )
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed; cannot add deadline rules")
        if owner_id is not None:
            owner = helpers.get_row(conn, "staff", owner_id)
            if not owner["active"]:
                raise RuleError(f"staff {owner_id} is inactive")
        rule_id = helpers.insert_fields(
            conn,
            "deadline_rules",
            matter_id=matter_id,
            title=title,
            kind=kind,
            owner_id=owner_id,
            interval_days=interval_days,
            anchor_on=anchor.isoformat(),
            end_on=end.isoformat() if end else None,
            max_occurrences=max_occurrences,
            status="active",
        )
        helpers.audit(
            conn,
            actor,
            "deadline_rule.create",
            "deadline_rules",
            rule_id,
            f"matter={matter_id} every {interval_days}d from {anchor.isoformat()}",
        )
        rule = helpers.get_row(conn, "deadline_rules", rule_id)
        _spawn_occurrence(conn, actor, rule, 1, None)
        return _rule_detail(conn, rule_id)


list_rules = listing.detail_lister(
    "deadline_rules|id|matter_id:int? status:str?",
    _rule_detail,
    ("eq:matter_id;choice:status", RULE_STATUSES),
)


def get_rule(store: Store, rule_id: int) -> entries.Record:
    return _rule_detail(store.conn, rule_id)


def _transition_rule(store: Store, actor: str, rule_id: int, target: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    allowed = {"paused": ("active",), "active": ("paused",), "ended": ("active", "paused")}[target]
    with store.write() as conn:
        rule = helpers.get_row(conn, "deadline_rules", rule_id)
        if rule["status"] not in allowed:
            raise StateError(
                f"deadline rule {rule_id} is {rule['status']}; cannot move to {target}"
            )
        conn.execute(
            "UPDATE deadline_rules SET status = ?, updated_at = ? WHERE id = ?",
            (target, helpers.now_iso(), rule_id),
        )
        helpers.audit(conn, actor, f"deadline_rule.{target}", "deadline_rules", rule_id)
        return _rule_detail(conn, rule_id)


def pause_rule(store: Store, actor: str, rule_id: int) -> entries.Record:
    return _transition_rule(store, actor, rule_id, "paused")


def resume_rule(store: Store, actor: str, rule_id: int) -> entries.Record:
    return _transition_rule(store, actor, rule_id, "active")


def end_rule(store: Store, actor: str, rule_id: int) -> entries.Record:
    return _transition_rule(store, actor, rule_id, "ended")


def generate_due(store: Store, actor: str, *, until: object) -> entries.Record:
    """Spawn every occurrence due on or before ``until`` for active rules.

    Catch-up generation after downtime: each missing occurrence in
    the chain is created in order, linked to its parent. Idempotent —
    a second run creates nothing.
    """
    actor, horizon = helpers.actor_date(actor, until, "until")
    created: list[entries.Record] = []
    with store.write() as conn:
        rules = conn.execute(
            "SELECT * FROM deadline_rules WHERE status = 'active' ORDER BY id"
        ).fetchall()
        for rule in rules:
            matter = helpers.get_row(conn, "matters", int(rule["matter_id"]))
            if matter["status"] == "closed":
                continue
            anchor = date.fromisoformat(rule["anchor_on"])
            occurrence = 1
            parent_id: int | None = None
            while True:
                due = occurrence_due(anchor, int(rule["interval_days"]), occurrence)
                if due > horizon or not _within_limits(rule, occurrence, due):
                    break
                before = conn.execute(
                    "SELECT id FROM deadlines WHERE rule_id = ? AND occurrence = ?",
                    (rule["id"], occurrence),
                ).fetchone()
                spawned = _spawn_occurrence(conn, actor, rule, occurrence, parent_id)
                if spawned is not None:
                    parent_id = int(spawned["id"])
                    if before is None:
                        created.append(spawned)
                occurrence += 1
    return {"until": horizon.isoformat(), "created": created, "count": len(created)}


def spawn_next_after_resolution(
    conn: entries.Conn, actor: str, deadline: entries.Row
) -> entries.Record | None:
    """Chain hook called when an occurrence is resolved.

    Returns the next occurrence, or None when the deadline is not part
    of a rule, the rule is paused/ended, the matter is closed, or the
    rule's date/count limits are exhausted (which ends the rule).
    """
    if deadline["rule_id"] is None or deadline["occurrence"] is None:
        return None
    rule = helpers.get_row(conn, "deadline_rules", int(deadline["rule_id"]))
    if rule["status"] != "active":
        return None
    matter = helpers.get_row(conn, "matters", int(rule["matter_id"]))
    if matter["status"] == "closed":
        return None
    next_occurrence = int(deadline["occurrence"]) + 1
    spawned = _spawn_occurrence(conn, actor, rule, next_occurrence, int(deadline["id"]))
    if spawned is None:
        conn.execute(
            "UPDATE deadline_rules SET status = 'ended', updated_at = ? WHERE id = ?",
            (helpers.now_iso(), rule["id"]),
        )
        helpers.audit(
            conn,
            actor,
            "deadline_rule.ended",
            "deadline_rules",
            int(rule["id"]),
            "limits exhausted",
        )
    return spawned


def spawn_skipped_on_reopen(conn: entries.Conn, actor: str, matter_id: int) -> list[entries.Record]:
    """Generate the next occurrence skipped while the matter was closed.

    Resolving an occurrence on a closed matter does not chain (see
    ``spawn_next_after_resolution``), so reopening owes each active
    rule whose latest occurrence is already resolved exactly one next
    occurrence. A rule whose latest occurrence is still pending owes
    nothing, which also makes a second close/reopen cycle duplicate
    nothing; the (rule_id, occurrence) existence check in
    ``_spawn_occurrence`` is the backstop. Paused/ended rules are
    untouched, and a rule past its limits ends instead of spawning.
    The matter must already be back open when this is called.
    """
    spawned: list[entries.Record] = []
    rules = conn.execute(
        "SELECT id FROM deadline_rules WHERE matter_id = ? AND status = 'active' ORDER BY id",
        (matter_id,),
    ).fetchall()
    for rule in rules:
        latest = conn.execute(
            "SELECT * FROM deadlines WHERE rule_id = ? ORDER BY occurrence DESC LIMIT 1",
            (rule["id"],),
        ).fetchone()
        if latest is None or latest["status"] == "pending":
            continue
        nxt = spawn_next_after_resolution(conn, actor, latest)
        if nxt is not None:
            spawned.append(nxt)
    return spawned


def chain_for_deadline(store: Store, deadline_id: int) -> list[entries.Record]:
    """The full occurrence chain containing a deadline, in order."""
    deadline = helpers.get_row(store.conn, "deadlines", deadline_id)
    if deadline["rule_id"] is None:
        return [helpers.row_dict(deadline)]
    return helpers.select_rows(
        store.conn, "deadlines WHERE rule_id = ? ORDER BY occurrence", (deadline["rule_id"],)
    )
