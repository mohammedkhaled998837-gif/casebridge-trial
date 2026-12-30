"""File retention schedule, archival and legal-hold flags.

Administrative records management only: this module schedules when
closed files become due for review, archive or destruction under
policies the clinic itself sets, and it blocks those actions while
a legal-hold flag is set. It does not decide what the law requires
any clinic to keep; policy periods are the clinic's own choices,
and destruction always needs a named staff approver and a recorded
method. Destruction anonymises the record's identifying text in place
(title/name/summary/organisation) and says so in the result; row
ids and dates stay for audit counts.
"""

from datetime import date
from typing import cast

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

# Example starting points a clinic must review against its own
# obligations before use; seeded only on explicit request.
DEFAULT_POLICIES = (
    ("matter", 84, "destroy", "Closed matter files (example: 7 years)"),
    ("intake", 24, "destroy", "Declined intakes (example: 2 years)"),
    ("document", 84, "review", "Verified matter documents (example: 7 years)"),
    ("referral", 36, "review", "Completed/declined referrals (example: 3 years)"),
)


def add_months(day: date, months: int) -> date:
    """Calendar month addition with end-of-month clamping."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(index, 12)
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    last_day = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month]
    return date(year, month + 1, min(day.day, last_day))


# --- policies ----------------------------------------------------------


def set_policy(
    store: Store,
    actor: str,
    *,
    record_type: str,
    retain_months: int,
    action: str = "review",
    description: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    record_type = validation.require_choice(
        record_type, "record_type", validation.RETENTION_RECORD_TYPES
    )
    retain_months = validation.require_int(retain_months, "retain_months", minimum=0, maximum=1200)
    action = validation.require_choice(action, "action", validation.RETENTION_ACTIONS)
    description = validation.optional_text(description, "description")
    with store.write() as conn:
        existing = conn.execute(
            "SELECT * FROM retention_policies WHERE record_type = ?", (record_type,)
        ).fetchone()
        warning = ""
        if existing is not None and retain_months < int(existing["retain_months"]):
            warning = (
                f"WARNING policy shortened {existing['retain_months']} -> "
                f"{retain_months} months for {record_type}; existing "
                "retain-until dates are never pulled earlier by "
                "recalculate, and the original date stays in audit"
            )
        conn.execute(
            "INSERT INTO retention_policies (record_type, retain_months, action, description,"
            " active, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)"
            " ON CONFLICT (record_type) DO UPDATE SET retain_months = excluded.retain_months,"
            " action = excluded.action, description = excluded.description, active = 1,"
            " updated_at = excluded.updated_at",
            (record_type, retain_months, action, description, helpers.now_iso(), helpers.now_iso()),
        )
        policy = conn.execute(
            "SELECT * FROM retention_policies WHERE record_type = ?", (record_type,)
        ).fetchone()
        helpers.audit(
            conn,
            actor,
            "retention.policy",
            "retention_policies",
            int(policy["id"]),
            f"{record_type} retain_months: "
            f"{existing['retain_months'] if existing else 'none'} -> "
            f"{retain_months} action={action} {warning}".strip(),
        )
        result = helpers.row_dict(policy)
        result["warning"] = warning
        return result


def seed_default_policies(store: Store, actor: str) -> entries.Record:
    """Create example policies for record types that have none yet."""
    actor = helpers.require_actor(actor)
    created = []
    for record_type, months, action, description in DEFAULT_POLICIES:
        existing = store.conn.execute(
            "SELECT id FROM retention_policies WHERE record_type = ?", (record_type,)
        ).fetchone()
        if existing is None:
            created.append(
                set_policy(
                    store,
                    actor,
                    record_type=record_type,
                    retain_months=months,
                    action=action,
                    description=description,
                )
            )
    return {"created": created, "count": len(created)}


list_policies = listing.row_lister("retention_policies|record_type|", "*")


def deactivate_policy(store: Store, actor: str, policy_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        policy = helpers.get_row(conn, "retention_policies", policy_id)
        if not policy["active"]:
            raise StateError(f"retention policy {policy_id} is already inactive")
        helpers.update_fields(conn, "retention_policies", policy_id, active=0)
        helpers.audit(conn, actor, "retention.policy_deactivate", "retention_policies", policy_id)
        return helpers.row_dict(helpers.get_row(conn, "retention_policies", policy_id))


# --- schedule generation ------------------------------------------------

# Terminal records and the date their retention clock starts.
_SOURCES: dict[str, str] = {
    "matter": "SELECT id, closed_on AS trigger_on FROM matters"
    " WHERE status = 'closed' AND closed_on IS NOT NULL",
    "intake": "SELECT id, received_on AS trigger_on FROM intakes WHERE status = 'declined'",
    "document": "SELECT id, COALESCE(received_on, substr(created_at, 1, 10))"
    " AS trigger_on FROM documents"
    " WHERE status IN ('verified', 'waived', 'not_applicable')",
    "referral": "SELECT id, sent_on AS trigger_on FROM referrals"
    " WHERE status IN ('completed', 'declined')",
}


def generate_schedule(store: Store, actor: str, *, recalculate: bool = False) -> entries.Record:
    """Create retention items for terminal records under active policies.

    Idempotent: existing items are left alone unless ``recalculate``
    asks to re-derive retain-until dates for still-retained,
    unheld items after a policy change.
    """
    actor = helpers.require_actor(actor)
    created = 0
    recalculated = 0
    skipped_no_policy: entries.StrList = []
    with store.write() as conn:
        policies = {
            row["record_type"]: row
            for row in conn.execute("SELECT * FROM retention_policies WHERE active = 1").fetchall()
        }
        for record_type, sql in _SOURCES.items():
            policy = policies.get(record_type)
            if policy is None:
                skipped_no_policy.append(record_type)
                continue
            for record in conn.execute(sql).fetchall():
                trigger = date.fromisoformat(record["trigger_on"])
                retain_until = add_months(trigger, int(policy["retain_months"]))
                existing = conn.execute(
                    "SELECT * FROM retention_items WHERE record_type = ? AND entity_id = ?",
                    (record_type, record["id"]),
                ).fetchone()
                if existing is None:
                    helpers.insert_fields(
                        conn,
                        "retention_items",
                        record_type=record_type,
                        entity_id=record["id"],
                        trigger_on=trigger.isoformat(),
                        retain_until=retain_until.isoformat(),
                    )
                    created += 1
                elif (
                    recalculate
                    and existing["status"] == "retained"
                    and not existing["legal_hold"]
                    and existing["retain_until"] < retain_until.isoformat()
                ):  # recalculate only extends; shortening never pulls
                    # a retain-until date earlier (original kept)
                    helpers.update_fields(
                        conn,
                        "retention_items",
                        existing["id"],
                        retain_until=retain_until.isoformat(),
                    )
                    recalculated += 1
        helpers.audit(
            conn,
            actor,
            "retention.generate",
            "retention_items",
            0,
            f"created={created} recalculated={recalculated}",
        )
    return {
        "created": created,
        "recalculated": recalculated,
        "skipped_no_policy": skipped_no_policy,
    }


def _item_flags(conn: entries.Conn, item: entries.Record, day: date, item_id: int) -> None:
    item["legal_hold"] = bool(item["legal_hold"])
    policy = conn.execute(
        "SELECT * FROM retention_policies WHERE record_type = ?", (item["record_type"],)
    ).fetchone()
    item["policy_action"] = policy["action"] if policy else None
    # Archiving early does not end retention: the item still falls due
    # at retain_until for review/destruction. Only when the policy
    # action itself is archive is an archived item disposition-done.
    disposition_done = item["status"] == "destroyed" or (
        item["status"] == "archived" and item["policy_action"] == "archive"
    )
    item["due"] = not disposition_done and item["retain_until"] <= day.isoformat()
    item["days_until_due"] = (date.fromisoformat(item["retain_until"]) - day).days
    item["entity_label"] = _entity_label(conn, item["record_type"], int(item["entity_id"]))


def _present_item_as_of(item: entries.Record, day: date) -> entries.Record:
    """Stand a retention item as it stood on ``day``.

    Archiving, destruction and legal-hold placement/release are dated
    milestones: one dated after ``day`` had not happened yet in that
    day's view, so a later disposition or hold never rewrites an
    earlier report. A milestone with no recorded day (an old row)
    keeps its current standing; no day is invented for it. Extending
    ``retain_until`` and changing the policy action record no day, so
    those two stay at their current values in every view.
    """
    presented = dict(item)
    stamp = day.isoformat()
    if presented.get("destroyed_on") and presented["destroyed_on"] > stamp:
        presented["destroyed_on"] = None
        presented["destruction_method"] = None
        presented["approved_by"] = None
        presented["status"] = (
            "archived"
            if presented.get("archived_on") and presented["archived_on"] <= stamp
            else "retained"
        )
    if presented.get("archived_on") and presented["archived_on"] > stamp:
        presented["archived_on"] = None
        if presented["status"] == "archived":
            presented["status"] = "retained"
    placed_on = presented.get("hold_placed_on")
    released_on = presented.get("hold_released_on")
    if placed_on and placed_on > stamp:
        presented["legal_hold"] = 0
        presented["hold_reason"] = None
        presented["hold_placed_by"] = None
        presented["hold_placed_on"] = None
        presented["hold_released_on"] = None
    elif placed_on and released_on and released_on > stamp:
        # Released only later: on ``day`` the hold was still on.
        presented["legal_hold"] = 1
        presented["hold_released_on"] = None
    return presented


def item_detail(conn: entries.Conn, item_id: int, *, as_of: object = None) -> entries.Record:
    day = validation.as_of_day(as_of)
    row = helpers.get_row(conn, "retention_items", item_id)
    item = _present_item_as_of(helpers.row_dict(row), day)
    _item_flags(conn, item, day, item_id)
    return item


def _entity_label(conn: entries.Conn, record_type: str, entity_id: int) -> entries.OptText:
    queries = {
        "matter": "SELECT title AS label FROM matters WHERE id = ?",
        "intake": "SELECT issue_area || ' intake' AS label FROM intakes WHERE id = ?",
        "document": "SELECT name AS label FROM documents WHERE id = ?",
        "referral": "SELECT organisation AS label FROM referrals WHERE id = ?",
    }
    row = conn.execute(queries[record_type], (entity_id,)).fetchone()
    return str(row["label"]) if row else None


def list_items(
    store: Store,
    *,
    status: str | None = None,
    record_type: str | None = None,
    due_before: object = None,
    legal_hold: bool | None = None,
    as_of: object = None,
) -> list[entries.Record]:
    """Retention items as they stood on the as-of day.

    An item whose retention clock had not started yet on that day is
    not in that day's list, and the status and legal-hold filters
    judge the presented standing, not today's.
    """
    day = validation.as_of_day(as_of)
    if status is not None:
        status = validation.require_choice(status, "status", ("retained", "archived", "destroyed"))
    if record_type is not None:
        record_type = validation.require_choice(
            record_type, "record_type", validation.RETENTION_RECORD_TYPES
        )
    due_stamp = (
        validation.parse_date(due_before, "due_before").isoformat()
        if due_before is not None
        else None
    )
    rows = store.conn.execute(
        "SELECT * FROM retention_items WHERE trigger_on <= ? ORDER BY retain_until, id",
        (day.isoformat(),),
    ).fetchall()
    items: list[entries.Record] = []
    for row in rows:
        item = _present_item_as_of(helpers.row_dict(row), day)
        _item_flags(store.conn, item, day, int(item["id"]))
        if status is not None and item["status"] != status:
            continue
        if record_type is not None and item["record_type"] != record_type:
            continue
        if due_stamp is not None and item["retain_until"] > due_stamp:
            continue
        if legal_hold is not None and item["legal_hold"] is not legal_hold:
            continue
        items.append(item)
    return items


def get_item(store: Store, item_id: int, *, as_of: object = None) -> entries.Record:
    day = validation.as_of_day(as_of)
    return item_detail(store.conn, item_id, as_of=day)


# --- holds and disposition ----------------------------------------------


def place_hold(
    store: Store, actor: str, item_id: int, *, reason: str, placed_by: int, placed_on: object
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason", max_len=1000)
    placed = validation.require_not_future(
        validation.parse_date(placed_on, "placed_on"), "placed_on"
    )
    with store.write() as conn:
        item = helpers.get_row(conn, "retention_items", item_id)
        # An early-archived file is still inside its retention period
        # and can be held; only a destroyed item cannot.
        if item["status"] == "destroyed":
            raise StateError(
                f"retention item {item_id} is destroyed; hold can only be placed before destruction"
            )
        if item["legal_hold"]:
            raise StateError(f"retention item {item_id} is already on legal hold")
        staff = helpers.get_row(conn, "staff", placed_by)
        if not staff["active"]:
            raise RuleError(f"staff {placed_by} is inactive")
        helpers.update_fields(
            conn,
            "retention_items",
            item_id,
            legal_hold=1,
            hold_reason=reason,
            hold_placed_by=placed_by,
            hold_placed_on=placed.isoformat(),
            hold_released_on=None,
        )
        helpers.audit(conn, actor, "retention.hold_place", "retention_items", item_id, reason)
        return item_detail(conn, item_id)


def release_hold(
    store: Store, actor: str, item_id: int, *, reason: str, released_on: object
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason", max_len=1000)
    released = validation.require_not_future(
        validation.parse_date(released_on, "released_on"), "released_on"
    )
    with store.write() as conn:
        item = helpers.get_row(conn, "retention_items", item_id)
        if not item["legal_hold"]:
            raise StateError(f"retention item {item_id} is not on legal hold")
        if item["hold_placed_on"] and released.isoformat() < item["hold_placed_on"]:
            raise ValidationError("released_on cannot be before hold_placed_on")
        helpers.update_fields(
            conn,
            "retention_items",
            item_id,
            legal_hold=0,
            hold_released_on=released.isoformat(),
            note=f"hold released: {reason}",
        )
        helpers.audit(conn, actor, "retention.hold_release", "retention_items", item_id, reason)
        return item_detail(conn, item_id)


def archive_item(store: Store, actor: str, item_id: int, *, archived_on: object) -> entries.Record:
    actor = helpers.require_actor(actor)
    archived = validation.require_not_future(
        validation.parse_date(archived_on, "archived_on"), "archived_on"
    )
    with store.write() as conn:
        item = helpers.get_row(conn, "retention_items", item_id)
        if item["legal_hold"]:
            raise RuleError(f"retention item {item_id} is on legal hold; archive blocked")
        if item["status"] != "retained":
            raise StateError(f"retention item {item_id} is {item['status']}")
        # Archiving a closed file does not end retention: the
        # retain-until date still governs review/destruction.
        _check_entity_terminal(conn, item)
        helpers.update_fields(
            conn, "retention_items", item_id, status="archived", archived_on=archived.isoformat()
        )
        helpers.audit(conn, actor, "retention.archive", "retention_items", item_id)
        return item_detail(conn, item_id, as_of=archived)


def _check_entity_terminal(conn: entries.Conn, item: entries.Row) -> entries.Row:
    """Recheck at disposition: entity still terminal, policy active."""
    checks = {
        "matter": ("matters", "status = 'closed'"),
        "intake": ("intakes", "status = 'declined'"),
        "document": ("documents", "status IN ('verified','waived','not_applicable')"),
        "referral": ("referrals", "status IN ('completed','declined')"),
    }
    table, condition = checks[str(item["record_type"])]
    row = conn.execute(
        f"SELECT id FROM {table} WHERE id = ? AND {condition}", (item["entity_id"],)
    ).fetchone()
    if row is None:
        raise RuleError(
            f"{item['record_type']} {item['entity_id']} is no longer "
            "terminal (reopened or changed); disposition refused"
        )
    policy = conn.execute(
        "SELECT * FROM retention_policies WHERE record_type = ?", (item["record_type"],)
    ).fetchone()
    if policy is None or not policy["active"]:
        raise RuleError(
            f"no active retention policy for {item['record_type']}; "
            "disposition refused until the clinic reactivates one"
        )
    return cast(entries.Row, policy)


def _anonymise(conn: entries.Conn, item: entries.Row) -> list[str]:
    """Blank identifying text of the destroyed record in place."""
    updates = {
        "matter": ("matters", "title = '[destroyed]', summary = ''"),
        "intake": ("intakes", "summary = '[destroyed]'"),
        "document": ("documents", "name = '[destroyed]'"),
        "referral": ("referrals", "organisation = '[destroyed]', contact_name = ''"),
    }
    table, assignments = updates[str(item["record_type"])]
    columns = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    kept = [a for a in assignments.split(", ") if a.split(" ")[0] in columns]
    if kept:
        conn.execute(f"UPDATE {table} SET {', '.join(kept)} WHERE id = ?", (item["entity_id"],))
    return kept


def destroy_item(
    store: Store, actor: str, item_id: int, *, destroyed_on: object, method: str, approved_by: int
) -> entries.Record:
    """Record destruction; blocked by holds and unexpired retention."""
    actor = helpers.require_actor(actor)
    destroyed = validation.require_not_future(
        validation.parse_date(destroyed_on, "destroyed_on"), "destroyed_on"
    )
    method = validation.require_text(method, "method")
    with store.write() as conn:
        item = helpers.get_row(conn, "retention_items", item_id)
        if item["legal_hold"]:
            raise RuleError(f"retention item {item_id} is on legal hold; destruction blocked")
        if item["status"] == "destroyed":
            raise StateError(f"retention item {item_id} is already destroyed")
        if destroyed.isoformat() < item["retain_until"]:
            raise RuleError(
                f"retention runs until {item['retain_until']}; destruction before then refused"
            )
        approver = helpers.get_row(conn, "staff", approved_by)
        if not approver["active"]:
            raise RuleError(f"approver {approved_by} is inactive")
        policy = _check_entity_terminal(conn, item)
        if policy["action"] != "destroy":
            raise RuleError(
                f"policy action for {item['record_type']} is "
                f"'{policy['action']}', not 'destroy'; review/extend "
                "instead of destroying"
            )
        anonymised = _anonymise(conn, item)
        helpers.update_fields(
            conn,
            "retention_items",
            item_id,
            status="destroyed",
            destroyed_on=destroyed.isoformat(),
            destruction_method=method,
            approved_by=approved_by,
        )
        helpers.audit(
            conn,
            actor,
            "retention.destroy",
            "retention_items",
            item_id,
            f"{method} anonymised={anonymised}",
        )
        result = item_detail(conn, item_id)
        result["anonymised"] = anonymised
        result["data_note"] = "identifying text blanked in place; ids/dates kept for audit"
        return result


def extend_retention(
    store: Store, actor: str, item_id: int, *, retain_until: object, reason: str
) -> entries.Record:
    """Review outcome: keep the file longer, with a recorded reason."""
    actor = helpers.require_actor(actor)
    new_until = validation.parse_date(retain_until, "retain_until")
    reason = validation.require_text(reason, "reason", max_len=1000)
    with store.write() as conn:
        item = helpers.get_row(conn, "retention_items", item_id)
        if item["status"] == "destroyed":
            raise StateError(f"retention item {item_id} is already destroyed")
        if new_until.isoformat() <= item["retain_until"]:
            raise ValidationError("new retain_until must be after the current date")
        helpers.update_fields(
            conn,
            "retention_items",
            item_id,
            retain_until=new_until.isoformat(),
            note=f"extended: {reason}",
        )
        helpers.audit(conn, actor, "retention.extend", "retention_items", item_id, reason)
        return item_detail(conn, item_id)


def retention_report(store: Store, *, as_of: object = None, within_days: int) -> entries.Record:
    """Delegate to retention_reports (API compatibility)."""
    from .retention_reports import retention_report as _report

    return _report(store, as_of=as_of, within_days=within_days)


def write_retention_csv(
    store: Store, path: str, *, as_of: object = None, due_only: bool = False
) -> entries.Record:
    """Delegate to retention_reports (API compatibility)."""
    from .retention_reports import write_retention_csv as _write

    return _write(store, path, as_of=as_of, due_only=due_only)
