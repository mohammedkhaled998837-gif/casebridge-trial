"""Personal protective equipment stock, issues and returns.

Operations only. An item states its total stock, reorder level and
optional expiry; available quantity is always derived as stock
minus outstanding issues, never typed in. Issuing more than is
available, issuing expired or retired stock, and returning more
than was issued are all refused. Restocking raises total stock
with a stated quantity. Storage location never exports or appears
in reports.
"""

from datetime import date

from . import entries, helpers, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("gloves", "mask", "apron", "eye_protection", "hi_vis", "ear_defenders", "other")
STATUSES = validation.ACTIVE_RETIRED
CONDITIONS = ("", "good", "damaged", "consumed", "lost")


def item_detail(conn: entries.Conn, item_id: int, *, as_of: date | None = None) -> entries.Record:
    day = as_of or date.today()
    item = helpers.row_dict(helpers.get_row(conn, "ppe_items", item_id))
    outstanding = int(
        conn.execute(
            "SELECT COALESCE(SUM(quantity - returned_quantity), 0) FROM ppe_issues"
            " WHERE item_id = ?",
            (item_id,),
        ).fetchone()[0]
    )
    item["outstanding"] = outstanding
    item["available"] = int(item["stock_quantity"]) - outstanding
    item["expired"] = bool(item["expiry_on"] and str(item["expiry_on"]) < day.isoformat())
    item["below_reorder"] = bool(
        item["status"] == "active" and item["available"] <= int(item["reorder_level"])
    )
    return item


def add_item(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "gloves",
    size: str = "",
    stock_quantity: int = 0,
    reorder_level: int = 0,
    expiry_on: object = None,
    location_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    code = validation.require_text(code, "code", max_len=60).upper()
    kind = validation.require_choice(kind, "kind", KINDS)
    size = validation.optional_text(size, "size", max_len=30)
    stock_quantity = validation.require_int(
        stock_quantity, "stock_quantity", minimum=0, maximum=1000000
    )
    reorder_level = validation.require_int(
        reorder_level, "reorder_level", minimum=0, maximum=1000000
    )
    if reorder_level > stock_quantity and stock_quantity:
        raise ValidationError("reorder_level cannot exceed initial stock_quantity")
    expiry = validation.parse_date(expiry_on, "expiry_on") if expiry_on is not None else None
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if conn.execute("SELECT id FROM ppe_items WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"PPE item {code} already exists")
        item_id = helpers.insert_fields(
            conn,
            "ppe_items",
            "code kind size stock_quantity reorder_level expiry_on location_detail note",
            (
                code,
                kind,
                size,
                stock_quantity,
                reorder_level,
                expiry.isoformat() if expiry else None,
                location_detail,
                note,
            ),
        )
        helpers.audit(conn, actor, "ppe.item_add", "ppe_items", item_id, code)
        return item_detail(conn, item_id)


def restock_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    quantity: int,
    expiry_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    quantity = validation.require_int(quantity, "quantity", minimum=1, maximum=1000000)
    expiry = validation.parse_date(expiry_on, "expiry_on") if expiry_on is not None else None
    note = validation.optional_text(note, "note", max_len=500)
    with store.write() as conn:
        item = helpers.get_row(conn, "ppe_items", item_id)
        if item["status"] == "retired":
            raise StateError(f"PPE item {item_id} is retired")
        conn.execute(
            "UPDATE ppe_items SET stock_quantity = stock_quantity + ?,"
            " expiry_on = COALESCE(?, expiry_on), note = ?, updated_at = ? WHERE id = ?",
            (
                quantity,
                expiry.isoformat() if expiry else None,
                note or item["note"],
                helpers.now_iso(),
                item_id,
            ),
        )
        helpers.audit(conn, actor, "ppe.restock", "ppe_items", item_id, f"qty={quantity}")
        return item_detail(conn, item_id)


def retire_item(store: Store, actor: str, item_id: int, *, note: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        item = helpers.get_row(conn, "ppe_items", item_id)
        if item["status"] == "retired":
            raise StateError(f"PPE item {item_id} is already retired")
        if item_detail(conn, item_id)["outstanding"]:
            raise RuleError("cannot retire PPE with outstanding issues")
        helpers.update_fields(conn, "ppe_items", item_id, "status note", ("retired", note))
        helpers.audit(conn, actor, "ppe.retire", "ppe_items", item_id, "")
        return item_detail(conn, item_id)


list_items = listing.detail_lister(
    "ppe_items|code, id|status:str? kind:str? as_of:object",
    item_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


def issue_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    staff_id: int,
    quantity: int = 1,
    issued_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    quantity = validation.require_int(quantity, "quantity", minimum=1, maximum=100000)
    day = validation.parse_date(issued_on, "issued_on") if issued_on is not None else date.today()
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        item = helpers.get_row(conn, "ppe_items", item_id)
        if item["status"] == "retired":
            raise StateError(f"PPE item {item_id} is retired")
        helpers.active_staff(conn, staff_id)
        detail = item_detail(conn, item_id, as_of=day)
        if detail["expired"]:
            raise RuleError(f"PPE item {item['code']} expired {item['expiry_on']}")
        if quantity > int(detail["available"]):
            raise RuleError(
                f"only {detail['available']} of {item['code']} available, cannot issue {quantity}"
            )
        issue_id = helpers.insert_fields(
            conn,
            "ppe_issues",
            "item_id staff_id issued_on quantity note",
            (item_id, staff_id, day.isoformat(), quantity, note),
        )
        helpers.audit(conn, actor, "ppe.issue", "ppe_issues", issue_id, f"qty={quantity}")
        result = helpers.row_dict(helpers.get_row(conn, "ppe_issues", issue_id))
        result["available_after"] = item_detail(conn, item_id, as_of=day)["available"]
        return result


def return_item(
    store: Store,
    actor: str,
    issue_id: int,
    *,
    quantity: int,
    returned_on: object = None,
    condition: str = "good",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    quantity = validation.require_int(quantity, "quantity", minimum=1, maximum=100000)
    condition = validation.require_choice(condition, "condition", CONDITIONS[1:])
    day = (
        validation.parse_date(returned_on, "returned_on")
        if returned_on is not None
        else date.today()
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        issue = helpers.get_row(conn, "ppe_issues", issue_id)
        outstanding = int(issue["quantity"]) - int(issue["returned_quantity"])
        if outstanding <= 0:
            raise StateError(f"PPE issue {issue_id} is fully returned")
        if quantity > outstanding:
            raise RuleError(f"only {outstanding} outstanding on issue {issue_id}")
        if day.isoformat() < str(issue["issued_on"]):
            raise ValidationError("returned_on cannot be before issued_on")
        conn.execute(
            "UPDATE ppe_issues SET returned_quantity = returned_quantity + ?, returned_on = ?,"
            " condition = ?, note = ?, updated_at = ? WHERE id = ?",
            (
                quantity,
                day.isoformat(),
                condition,
                note or issue["note"],
                helpers.now_iso(),
                issue_id,
            ),
        )
        helpers.audit(conn, actor, "ppe.return", "ppe_issues", issue_id, f"qty={quantity}")
        result = helpers.row_dict(helpers.get_row(conn, "ppe_issues", issue_id))
        result["outstanding_after"] = int(result["quantity"]) - int(result["returned_quantity"])
        return result


def write_off_issue(
    store: Store, actor: str, issue_id: int, *, note: str, on: object = None
) -> entries.Record:
    """Write off outstanding PPE as consumed/lost, shrinking total stock."""
    actor = helpers.require_actor(actor)
    note = validation.require_text(note, "note", max_len=500)
    day = validation.parse_date(on, "on") if on is not None else date.today()
    with store.write() as conn:
        issue = helpers.get_row(conn, "ppe_issues", issue_id)
        outstanding = int(issue["quantity"]) - int(issue["returned_quantity"])
        if outstanding <= 0:
            raise StateError(f"PPE issue {issue_id} has nothing outstanding")
        if day.isoformat() < str(issue["issued_on"]):
            raise ValidationError("on cannot be before issued_on")
        conn.execute(
            "UPDATE ppe_issues SET returned_quantity = quantity, returned_on = ?,"
            " condition = 'consumed', note = ?, updated_at = ? WHERE id = ?",
            (day.isoformat(), note, helpers.now_iso(), issue_id),
        )
        conn.execute(
            "UPDATE ppe_items SET stock_quantity = stock_quantity - ?, updated_at = ? WHERE id = ?",
            (outstanding, helpers.now_iso(), int(issue["item_id"])),
        )
        helpers.audit(conn, actor, "ppe.write_off", "ppe_issues", issue_id, f"qty={outstanding}")
        return helpers.row_dict(helpers.get_row(conn, "ppe_issues", issue_id))


def list_issues(
    store: Store,
    *,
    item_id: int | None = None,
    staff_id: int | None = None,
    outstanding_only: bool = False,
) -> list[entries.Record]:
    result = listing.row_list(
        store,
        "ppe_issues|issued_on, id",
        "id, item_id, staff_id, issued_on, quantity, returned_quantity, returned_on, condition",
        (
            ("parent", "item_id", item_id, "ppe_items"),
            ("parent", "staff_id", staff_id, "staff"),
            ("unless", "quantity > returned_quantity", not outstanding_only),
        ),
    )
    for entry in result:
        entry["outstanding"] = int(entry["quantity"]) - int(entry["returned_quantity"])
    return result


def ppe_report(
    store: Store, *, as_of: object = None, expiry_within_days: int = 30
) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    expiry_within_days = validation.require_int(expiry_within_days, "expiry_within_days", 0, 1095)
    items = list_items(store, as_of=day)
    rows = helpers.project_all(
        items,
        "item_id=id code kind size status stock_quantity outstanding available "
        "reorder_level below_reorder expiry_on expired",
    )
    from datetime import timedelta

    horizon = (day + timedelta(days=expiry_within_days)).isoformat()
    expiring = [
        e
        for e in rows
        if e["status"] == "active"
        and e["expiry_on"]
        and day.isoformat() <= str(e["expiry_on"]) <= horizon
    ]
    outstanding = list_issues(store, outstanding_only=True)
    return {
        "as_of": day.isoformat(),
        "items": rows,
        "below_reorder": [e for e in rows if e["below_reorder"]],
        "expired": [e for e in rows if e["expired"] and e["status"] == "active"],
        "expiring_soon": expiring,
        "outstanding_issues": outstanding,
        "totals": {
            "items": len(rows),
            "active": sum(1 for e in rows if e["status"] == "active"),
            "available_units": sum(int(e["available"]) for e in rows if e["status"] == "active"),
            "outstanding_units": sum(int(e["outstanding"]) for e in rows),
            "below_reorder": sum(1 for e in rows if e["below_reorder"]),
            "expired": sum(1 for e in rows if e["expired"] and e["status"] == "active"),
        },
    }
