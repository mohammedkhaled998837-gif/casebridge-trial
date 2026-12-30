"""Consumables inventory: stock movements, counts and reorder points.

Operations only. Supply items are the clinic's consumables (paper,
toner, envelopes, cleaning stock) — distinct from the equipment asset
register, which tracks durable items by tag and custodian. Stock on
hand is derived from movements (receipts and positive adjustments
add; issues, write-offs and negative adjustments subtract) and can
never be driven below zero by an issue. A physical count snapshots
the expected quantity; any variance stays visible until resolved
with a note, and resolving a variance records the correcting
adjustment so the derived stock matches the shelf. Movement reasons
and supplier references never export as a CSV register.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

ITEM_STATUSES = ("active", "discontinued")
CATEGORIES = tuple("stationery printing postage cleaning refreshments it_consumables other".split())
MOVEMENT_KINDS = ("receipt", "issue", "adjustment", "write_off")
_SIGN = {"receipt": 1, "issue": -1, "write_off": -1}


def _stock(conn: Conn, item_id: int, as_of: date | None = None) -> int:
    total = 0
    rows = conn.execute(
        "SELECT kind, quantity FROM supply_movements WHERE item_id = ?"
        " AND (? IS NULL OR occurred_on <= ?)",
        (item_id, as_of.isoformat() if as_of else None, as_of.isoformat() if as_of else None),
    ).fetchall()
    for row in rows:
        kind = str(row["kind"])
        qty = int(row["quantity"])
        total += qty if kind == "adjustment" else _SIGN[kind] * qty
    return total


def _item_flags(conn: Conn, item: Record, day: date, item_id: int) -> None:
    item["stock_on_hand"] = _stock(conn, item_id, as_of=day)
    item["below_reorder"] = bool(
        item["status"] == "active" and int(item["stock_on_hand"]) <= int(item["reorder_level"])
    )
    item["suggested_order_qty"] = (
        max(0, int(item["target_level"]) - int(item["stock_on_hand"]))
        if item["below_reorder"]
        else 0
    )
    movements = helpers.select_rows(
        conn,
        "supply_movements WHERE item_id = ? AND occurred_on <= ? ORDER BY occurred_on, id",
        (item_id, day.isoformat()),
    )
    item["movements"] = movements
    item["movement_count"] = len(movements)
    counts = helpers.select_rows(
        conn,
        "supply_counts WHERE item_id = ? AND counted_on <= ? ORDER BY counted_on, id",
        (item_id, day.isoformat()),
    )
    for count in counts:
        if count.get("resolved_on") and str(count["resolved_on"]) > day.isoformat():
            count["status"] = "variance"
            count["resolved_on"] = None
            count["resolution_note"] = ""
    item["counts"] = counts
    item["unresolved_variances"] = sum(1 for c in counts if c["status"] == "variance")
    item["last_counted_on"] = counts[-1]["counted_on"] if counts else None
    recent_issue = sum(
        int(m["quantity"])
        for m in movements
        if m["kind"] == "issue"
        and (day - timedelta(days=29)).isoformat() <= str(m["occurred_on"]) <= day.isoformat()
    )
    item["issued_last_30d"] = recent_issue
    item["days_of_stock_left"] = (
        round(int(item["stock_on_hand"]) / (recent_issue / 30), 1) if recent_issue else None
    )


item_detail = listing.detail_maker("supply_items", _item_flags, id_name="item_id")


def add_item(
    store: Store,
    actor: str,
    *,
    code: str,
    name: str,
    category: str = "stationery",
    unit: str = "each",
    reorder_level: int = 0,
    target_level: int = 0,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=40).upper()
    name = validation.require_text(name, "name")
    category = validation.require_choice(category, "category", CATEGORIES)
    unit = validation.require_text(unit, "unit", max_len=40)
    reorder_level = validation.require_int(
        reorder_level, "reorder_level", minimum=0, maximum=1_000_000
    )
    target_level = validation.require_int(
        target_level, "target_level", minimum=0, maximum=1_000_000
    )
    if target_level and target_level < reorder_level:
        raise ValidationError("target_level must be at least reorder_level")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM supply_items WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"supply item {code} already exists")
        item_id = helpers.insert_fields(
            conn,
            "supply_items",
            "code name category unit reorder_level target_level note",
            (code, name, category, unit, reorder_level, target_level, note),
        )
        return audited(conn, actor, "supplies.item_add", "supply_items", item_id, item_detail, code)


def transition_item(
    store: Store, actor: str, item_id: int, *, to_status: str, note: str = ""
) -> Record:
    actor, to_status = helpers.actor_choice(actor, to_status, "status", ITEM_STATUSES)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        item = helpers.get_row(conn, "supply_items", item_id)
        if str(item["status"]) == to_status:
            raise StateError(f"supply item {item_id} is already {to_status}")
        if to_status == "discontinued":
            if not note:
                raise ValidationError("discontinuing a supply item requires a note")
            stock = _stock(conn, item_id)
            if stock > 0:
                raise RuleError(
                    f"supply item {item['code']} still has {stock} in stock;"
                    " issue or write it off first"
                )
        helpers.update_fields(
            conn, "supply_items", item_id, "status note", (to_status, note or str(item["note"]))
        )
        return audited(
            conn, actor, "supplies.item_transition", "supply_items", item_id, item_detail, to_status
        )


def _insert_movement(
    conn: Conn,
    actor: str,
    *,
    item_id: int,
    kind: str,
    quantity: int,
    day: date,
    staff_id: int | None,
    premises_id: int | None,
    reason: str,
    reference: str,
    note: str,
) -> int:
    movement_id = helpers.insert_fields(
        conn,
        "supply_movements",
        "item_id kind quantity occurred_on staff_id premises_id reason reference note",
        (item_id, kind, quantity, day.isoformat(), staff_id, premises_id, reason, reference, note),
    )
    helpers.audit(
        conn, actor, "supplies.movement", "supply_movements", movement_id, f"{kind}:{quantity}"
    )
    return movement_id


def record_movement(
    store: Store,
    actor: str,
    *,
    item_id: int,
    kind: str,
    quantity: int,
    occurred_on: object = None,
    staff_id: int | None = None,
    premises_id: int | None = None,
    reason: str = "",
    reference: str = "",
    note: str = "",
) -> Record:
    actor, kind = helpers.actor_choice(actor, kind, "kind", MOVEMENT_KINDS)
    if kind == "adjustment":
        quantity = validation.require_int(
            quantity, "quantity", minimum=-1_000_000, maximum=1_000_000
        )
        if quantity == 0:
            raise ValidationError("an adjustment quantity cannot be zero")
        if not reason.strip():
            raise ValidationError("an adjustment requires a reason")
    else:
        quantity = validation.require_int(quantity, "quantity", minimum=1, maximum=1_000_000)
    if kind == "write_off" and not reason.strip():
        raise ValidationError("a write-off requires a reason")
    day = validation.require_not_future(
        validation.parse_date(occurred_on, "occurred_on")
        if occurred_on is not None
        else date.today(),
        "occurred_on",
    )
    reason = validation.optional_text(reason, "reason")
    reference = validation.optional_text(reference, "reference", max_len=120)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        item = helpers.get_row(conn, "supply_items", item_id)
        if item["status"] != "active" and kind != "write_off":
            raise StateError(f"supply item {item_id} is discontinued")
        if staff_id is not None:
            helpers.active_staff(conn, staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        stock = _stock(conn, item_id)
        delta = quantity if kind == "adjustment" else _SIGN[kind] * quantity
        if stock + delta < 0:
            raise RuleError(f"{kind} of {abs(quantity)} exceeds stock of {item['code']} ({stock})")
        _insert_movement(
            conn,
            actor,
            item_id=item_id,
            kind=kind,
            quantity=quantity,
            day=day,
            staff_id=staff_id,
            premises_id=premises_id,
            reason=reason,
            reference=reference,
            note=note,
        )
        return item_detail(conn, item_id, as_of=day)


def count_item(
    store: Store,
    actor: str,
    *,
    item_id: int,
    counted_qty: int,
    counter_staff_id: int,
    counted_on: object = None,
    note: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    counted_qty = validation.require_int(counted_qty, "counted_qty", minimum=0, maximum=1_000_000)
    day = validation.require_not_future(
        validation.parse_date(counted_on, "counted_on") if counted_on is not None else date.today(),
        "counted_on",
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.get_row(conn, "supply_items", item_id)
        helpers.active_staff(conn, counter_staff_id)
        expected = _stock(conn, item_id, as_of=day)
        variance = counted_qty - expected
        status = "balanced" if variance == 0 else "variance"
        count_id = helpers.insert_fields(
            conn,
            "supply_counts",
            "item_id counted_on counted_qty expected_qty variance_qty counter_staff_id status note",
            (
                item_id,
                day.isoformat(),
                counted_qty,
                expected,
                variance,
                counter_staff_id,
                status,
                note,
            ),
        )
        helpers.audit(conn, actor, "supplies.count", "supply_counts", count_id, status)
        detail = item_detail(conn, item_id, as_of=day)
        detail["count_id"] = count_id
        detail["variance_qty"] = variance
        return detail


def resolve_count_variance(
    store: Store, actor: str, count_id: int, *, resolution_note: str, on: object = None
) -> Record:
    """Resolve a count variance and record the correcting adjustment."""
    actor, resolution_note = helpers.actor_text(actor, resolution_note, "resolution_note")
    day = validation.require_not_future(
        validation.parse_date(on, "on") if on is not None else date.today(), "on"
    )
    with store.write() as conn:
        count = helpers.get_row(conn, "supply_counts", count_id)
        if count["status"] != "variance":
            raise StateError(f"supply count {count_id} has no open variance")
        item_id = int(count["item_id"])
        variance = int(count["variance_qty"])
        # Correct derived stock to the counted quantity, guarding zero.
        if _stock(conn, item_id) + variance < 0:
            raise RuleError("resolving this variance would take stock below zero")
        _insert_movement(
            conn,
            actor,
            item_id=item_id,
            kind="adjustment",
            quantity=variance,
            day=day,
            staff_id=int(count["counter_staff_id"]),
            premises_id=None,
            reason=f"count variance resolution: {resolution_note}",
            reference="",
            note="",
        )
        helpers.update_fields(
            conn,
            "supply_counts",
            count_id,
            "status resolution_note resolved_on",
            ("resolved", resolution_note, day.isoformat()),
        )
        helpers.audit(conn, actor, "supplies.count_resolve", "supply_counts", count_id, "")
        return item_detail(conn, item_id, as_of=day)


list_items = listing.detail_lister(
    "supply_items|category, code|status:str? category:str? as_of:object",
    item_detail,
    ("choice:status;choice:category;day", ITEM_STATUSES, CATEGORIES),
)


def _supplies_report_body(store: Store, day: date) -> Record:
    items = list_items(store, as_of=day)
    entries = helpers.project_all(
        items,
        "item_id=id code name category unit status stock_on_hand reorder_level "
        "target_level below_reorder suggested_order_qty issued_last_30d "
        "days_of_stock_left unresolved_variances last_counted_on",
    )
    active = [e for e in entries if e["status"] == "active"]
    reorder = [e for e in active if e["below_reorder"]]
    return {
        "as_of": day.isoformat(),
        "items": entries,
        "reorder_needed": reorder,
        "out_of_stock": [e for e in active if int(e["stock_on_hand"]) == 0],
        "unresolved_variances": [e for e in entries if int(e["unresolved_variances"]) > 0],
        "totals": {
            "items": len(entries),
            "active": len(active),
            "below_reorder": len(reorder),
            "out_of_stock": sum(1 for e in active if int(e["stock_on_hand"]) == 0),
            "unresolved_variances": sum(int(e["unresolved_variances"]) for e in entries),
            "never_counted": sum(1 for e in active if e["last_counted_on"] is None),
        },
    }


supplies_report = listing.report_maker(_supplies_report_body)
