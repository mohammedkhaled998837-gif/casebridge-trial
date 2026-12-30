"""Lost property: found items held for a stated retention period.

Operations only. Each item states its retention period when found;
the disposal deadline is derived, never typed in. An item can only be
returned to a named owner whose identity was checked, and can only be
disposed of or donated once the retention deadline has passed --
perishable and hazardous items excepted, with the reason recorded.
Valuables and documents carry minimum retention periods. Location,
description, owner and resolution detail never appear in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

CATEGORIES = tuple("clothing electronics documents valuables perishable hazardous other".split())
STATUSES = ("stored", "returned", "disposed", "donated")
MINIMUM_RETENTION_DAYS = {"valuables": 90, "documents": 30}
IMMEDIATE_DISPOSAL = ("perishable", "hazardous")


def _present_item_as_of(item: entries.Record, day: date) -> None:
    """Show the item as it stood on ``day``, not as it stands now.

    A return, disposal or donation dated after the day had not
    happened then, so the item was still stored and its owner and
    resolution detail were not recorded yet.
    """
    if item["resolved_on"] and str(item["resolved_on"]) > day.isoformat():
        item["status"] = "stored"
        item["resolved_on"] = None
        item["owner_detail"] = ""
        item["resolution_detail"] = ""


def _item_flags(conn: entries.Conn, item: entries.Record, day: date, item_id: int) -> None:
    _present_item_as_of(item, day)
    deadline = date.fromisoformat(str(item["found_on"])) + timedelta(
        days=int(item["retention_days"])
    )
    item["retention_deadline_on"] = deadline.isoformat()
    item["retention_passed"] = bool(item["status"] == "stored" and deadline <= day)
    item["days_stored"] = entries.days_since(item, "found_on", day)


item_detail = listing.detail_maker("lost_property_items", _item_flags, id_name="item_id")


def add_item(
    store: Store,
    actor: str,
    *,
    reference: str,
    found_by_staff_id: int,
    category: str = "other",
    found_on: object = None,
    premises_id: int | None = None,
    location_detail: str = "",
    description_detail: str = "",
    retention_days: int = 90,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reference = validation.require_text(reference, "reference", max_len=60).upper()
    category = validation.require_choice(category, "category", CATEGORIES)
    retention_days = validation.require_int(
        retention_days, "retention_days", minimum=0, maximum=1095
    )
    minimum = MINIMUM_RETENTION_DAYS.get(category, 0)
    if retention_days < minimum:
        raise ValidationError(f"{category} must be retained at least {minimum} days")
    day = validation.parse_date(found_on, "found_on") if found_on is not None else date.today()
    validation.require_not_future(day, "found_on")
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    description_detail = validation.optional_text(
        description_detail, "description_detail", max_len=500
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, found_by_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute(
            "SELECT id FROM lost_property_items WHERE reference = ?", (reference,)
        ).fetchone():
            raise RuleError(f"lost property {reference} already exists")
        item_id = helpers.insert_audited(
            conn,
            actor,
            "lost_property_items",
            "lost_property.add",
            reference=reference,
            category=category,
            found_on=day.isoformat(),
            found_by_staff_id=found_by_staff_id,
            premises_id=premises_id,
            location_detail=location_detail,
            description_detail=description_detail,
            retention_days=retention_days,
            note=note,
            audit_detail=reference,
        )
        return item_detail(conn, item_id)


def return_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    owner_detail: str,
    identity_checked: bool,
    returned_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, owner_detail = helpers.actor_text(actor, owner_detail, "owner_detail", 300)
    validation.require_present(identity_checked, "return requires an identity check")
    day = (
        validation.parse_date(returned_on, "returned_on")
        if returned_on is not None
        else date.today()
    )
    validation.require_not_future(day, "returned_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        item = helpers.get_row(conn, "lost_property_items", item_id)
        helpers.require_status(
            item,
            "stored",
            StateError,
            f"lost property {item_id} is {item['status']}; cannot return",
        )
        if day.isoformat() < str(item["found_on"]):
            raise ValidationError("returned_on cannot be before found_on")
        helpers.update_fields(
            conn,
            "lost_property_items",
            item_id,
            status="returned",
            owner_detail=owner_detail,
            resolved_on=day.isoformat(),
            note=note,
        )
        return audited(
            conn, actor, "lost_property.return", "lost_property_items", item_id, item_detail
        )


def resolve_item(
    store: Store,
    actor: str,
    item_id: int,
    *,
    outcome: str,
    resolution_detail: str,
    resolved_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, outcome = helpers.actor_choice(actor, outcome, "outcome", ("disposed", "donated"))
    resolution_detail = validation.require_text(resolution_detail, "resolution_detail", max_len=500)
    day = (
        validation.parse_date(resolved_on, "resolved_on")
        if resolved_on is not None
        else date.today()
    )
    validation.require_not_future(day, "resolved_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        item = helpers.get_row(conn, "lost_property_items", item_id)
        helpers.require_status(
            item,
            "stored",
            StateError,
            f"lost property {item_id} is {item['status']}; cannot resolve",
        )
        if day.isoformat() < str(item["found_on"]):
            raise ValidationError("resolved_on cannot be before found_on")
        if outcome == "donated" and item["category"] in IMMEDIATE_DISPOSAL:
            raise ValidationError(f"{item['category']} items cannot be donated")
        deadline = date.fromisoformat(str(item["found_on"])) + timedelta(
            days=int(item["retention_days"])
        )
        if day < deadline and item["category"] not in IMMEDIATE_DISPOSAL:
            raise StateError(
                f"retention runs until {deadline.isoformat()}; cannot {outcome[:-1]} yet"
            )
        helpers.update_audited(
            conn,
            actor,
            "lost_property_items",
            item_id,
            f"lost_property.{outcome}",
            status=outcome,
            resolved_on=day.isoformat(),
            resolution_detail=resolution_detail,
            note=note,
        )
        return item_detail(conn, item_id)


def list_items(
    store: Store, *, status: str | None = None, category: str | None = None, as_of: object = None
) -> list[entries.Record]:
    """Items found by the as-of day, in that day's status.

    The status filter matches the status the item had on the day,
    so an item returned in April still lists as stored in March;
    an item found after the day is not in the list at all.
    """
    if status is not None:
        status = validation.require_choice(status, "status", STATUSES)
    if category is not None:
        category = validation.require_choice(category, "category", CATEGORIES)
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    clauses = ["found_on <= ?"]
    params: list[object] = [day.isoformat()]
    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    rows = store.conn.execute(
        f"SELECT id FROM lost_property_items WHERE {' AND '.join(clauses)} ORDER BY found_on, id",
        params,
    ).fetchall()
    items = [item_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        items = [item for item in items if item["status"] == status]
    return items


def lost_property_report(
    store: Store, *, as_of: object = None, due_within_days: int = 14
) -> entries.Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = [
        helpers.project(
            i,
            "item_id=id reference category status found_on retention_deadline_on "
            "retention_passed days_stored resolved_on",
        )
        for i in list_items(store, as_of=day)
    ]
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    stored_by_category: entries.Counts = {}
    for entry in rows:
        if entry["status"] == "stored":
            key = str(entry["category"])
            stored_by_category[key] = stored_by_category.get(key, 0) + 1
    stored = entries.select(rows, "status=stored")
    return {
        "as_of": day.isoformat(),
        "items": rows,
        "retention_passed": entries.select(rows, "retention_passed"),
        "deadline_soon": [
            e for e in stored if day.isoformat() <= str(e["retention_deadline_on"]) <= horizon
        ],
        "longest_stored": sorted(stored, key=lambda e: -int(e["days_stored"]))[:5],
        "stored_by_category": stored_by_category,
        "totals": {
            "items": len(rows),
            "stored": len(stored),
            "returned": entries.count(rows, "status=returned"),
            "disposed": entries.count(rows, "status=disposed"),
            "donated": entries.count(rows, "status=donated"),
            "retention_passed": entries.count(rows, "retention_passed"),
            "return_rate_percent": (
                round(
                    100.0
                    * entries.count(rows, "status=returned")
                    / max(1, entries.count(rows, "status!=stored")),
                    1,
                )
                if any(e["status"] != "stored" for e in rows)
                else None
            ),
        },
    }
