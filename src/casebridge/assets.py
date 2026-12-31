"""Equipment asset register, custody, servicing and stocktake audits.

Operations only. Every custody change is an event; disposal needs a
supervisor/coordinator who is not the custodian, and a stocktake
snapshots the live register so missing or damaged items surface as
discrepancies instead of being quietly written off.
"""

import re
from datetime import date, timedelta

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store

ASSET_CATEGORIES = tuple(
    "laptop phone tablet printer furniture accessibility vehicle_equipment other".split()
)
ASSET_STATUSES = ("in_stock", "assigned", "in_repair", "lost", "disposed")
ASSET_CONDITIONS = ("good", "fair", "poor")
AUDIT_STATUSES = validation.COMPLETION_STATUSES
AUDIT_RESULTS = ("pending", "seen", "missing", "damaged")
APPROVER_ROLES = validation.LEAD_ROLES
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,39}$")


def _event(
    conn: entries.Conn,
    asset_id: int,
    kind: str,
    *,
    staff_id: int | None,
    approved_by_staff_id: int | None,
    on: date,
    note: str,
) -> None:
    helpers.insert_fields(
        conn,
        "asset_events",
        asset_id=asset_id,
        kind=kind,
        staff_id=staff_id,
        approved_by_staff_id=approved_by_staff_id,
        event_on=on.isoformat(),
        note=note,
    )


def asset_detail(
    conn: entries.Conn, asset_id: int, *, as_of: date | None = None, with_events: bool = False
) -> entries.Record:
    asset = helpers.row_dict(helpers.get_row(conn, "assets", asset_id))
    day = as_of or date.today()
    history.restore(conn, "assets", asset, day)
    live = asset["status"] != "disposed"
    service_due = asset["service_due_on"]
    asset["service_overdue"] = bool(
        live and service_due and date.fromisoformat(str(service_due)) < day
    )
    asset["service_due_soon"] = bool(
        live
        and service_due
        and day <= date.fromisoformat(str(service_due)) <= day + timedelta(days=30)
    )
    warranty = asset["warranty_until"]
    asset["warranty_expired"] = bool(live and warranty and date.fromisoformat(str(warranty)) < day)
    asset["warranty_expiring_soon"] = bool(
        live and warranty and day <= date.fromisoformat(str(warranty)) <= day + timedelta(days=30)
    )
    if with_events:
        asset["events"] = [
            event
            for event in helpers.child_rows(conn, "asset_events|asset_id|event_on, id", asset_id)
            if event["event_on"] <= day.isoformat()
        ]
    return asset


def add_asset(
    store: Store,
    actor: str,
    *,
    tag: str,
    name: str,
    category: str = "other",
    serial: str = "",
    location: str = "",
    custodian_staff_id: int | None = None,
    condition: str = "good",
    acquired_on: object = None,
    purchase_cents: int = 0,
    warranty_until: object = None,
    service_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, tag = helpers.actor_upper(actor, tag, "tag", 40)
    if not TAG_RE.match(tag):
        raise ValidationError("tag must be letters, digits, '-' or '_' (2-40 characters)")
    name = validation.require_text(name, "name")
    category = validation.require_choice(category, "category", ASSET_CATEGORIES)
    condition = validation.require_choice(condition, "condition", ASSET_CONDITIONS)
    serial = validation.optional_text(serial, "serial", max_len=120)
    location = validation.optional_text(location, "location", max_len=200)
    note = validation.optional_text(note, "note")
    purchase_cents = validation.require_int(
        purchase_cents, "purchase_cents", minimum=0, maximum=100_000_000
    )
    acquired = validation.optional_date(acquired_on, "acquired_on")
    if acquired is not None:
        validation.require_not_future(acquired, "acquired_on")
    warranty = validation.optional_date(warranty_until, "warranty_until")
    service_due = validation.optional_date(service_due_on, "service_due_on")
    if acquired and warranty and warranty < acquired:
        raise ValidationError("warranty_until cannot precede acquired_on")
    if acquired and service_due and service_due < acquired:
        raise ValidationError("service_due_on cannot precede acquired_on")
    with store.write() as conn:
        if custodian_staff_id is not None:
            helpers.active_staff(conn, custodian_staff_id)
        if conn.execute("SELECT id FROM assets WHERE tag = ?", (tag,)).fetchone() is not None:
            raise RuleError(f"asset tag {tag} already exists")
        status = "assigned" if custodian_staff_id is not None else "in_stock"
        asset_id = helpers.insert_fields(
            conn,
            "assets",
            tag=tag,
            name=name,
            category=category,
            serial=serial,
            location=location,
            custodian_staff_id=custodian_staff_id,
            status=status,
            condition=condition,
            acquired_on=entries.iso_or_none(acquired),
            purchase_cents=purchase_cents,
            warranty_until=entries.iso_or_none(warranty),
            service_due_on=entries.iso_or_none(service_due),
            note=note,
        )
        _event(
            conn,
            asset_id,
            "assigned" if custodian_staff_id is not None else "registered",
            staff_id=custodian_staff_id,
            approved_by_staff_id=None,
            on=acquired or date.today(),
            note=note,
        )
        helpers.audit(conn, actor, "asset.add", "assets", asset_id, tag)
        return asset_detail(conn, asset_id, with_events=True)


def assign_asset(
    store: Store, actor: str, asset_id: int, *, staff_id: int, on: object = None, location: str = ""
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    location = validation.optional_text(location, "location", max_len=200)
    with store.write() as conn:
        asset = helpers.fetch_status(
            conn, "assets", asset_id, "in_stock", "asset", "; cannot assign"
        )
        helpers.active_staff(conn, staff_id)
        history.remember(conn, "assets", asset, day)
        helpers.update_fields(
            conn,
            "assets",
            asset_id,
            status="assigned",
            custodian_staff_id=staff_id,
            location=helpers.keep_empty(location),
        )
        _event(
            conn,
            asset_id,
            "assigned",
            staff_id=staff_id,
            approved_by_staff_id=None,
            on=day,
            note=location,
        )
        helpers.audit(conn, actor, "asset.assign", "assets", asset_id, f"staff={staff_id}")
        return asset_detail(conn, asset_id, as_of=day, with_events=True)


def return_asset(
    store: Store,
    actor: str,
    asset_id: int,
    *,
    on: object = None,
    condition: entries.OptText = None,
    location: str = "",
    note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    if condition is not None:
        condition = validation.require_choice(condition, "condition", ASSET_CONDITIONS)
    location = validation.optional_text(location, "location", max_len=200)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        asset = helpers.fetch_status(
            conn, "assets", asset_id, "assigned", "asset", "; cannot return"
        )
        previous = asset["custodian_staff_id"]
        history.remember(conn, "assets", asset, day)
        helpers.update_fields(
            conn,
            "assets",
            asset_id,
            status="in_stock",
            custodian_staff_id=None,
            condition=helpers.keep_none(condition),
            location=helpers.keep_empty(location),
        )
        _event(
            conn,
            asset_id,
            "returned",
            staff_id=int(previous) if previous is not None else None,
            approved_by_staff_id=None,
            on=day,
            note=note,
        )
        helpers.audit(conn, actor, "asset.return", "assets", asset_id, note[:120])
        return asset_detail(conn, asset_id, as_of=day, with_events=True)


def transition_asset(
    store: Store,
    actor: str,
    asset_id: int,
    *,
    to_status: str,
    on: object = None,
    note: str = "",
    approved_by_staff_id: int | None = None,
    service_due_on: object = None,
) -> entries.Record:
    """Repair, lost/found and disposal transitions with approval gates."""
    actor, to_status, day, note = helpers.transition_inputs(
        actor,
        to_status,
        ("in_repair", "lost", "in_stock", "disposed"),
        on,
        note,
        "to_status/on/note",
    )
    validation.require_not_future(day, "on")
    service_due = validation.optional_date(service_due_on, "service_due_on")
    allowed: dict[str, tuple[str, ...]] = {
        "in_repair": ("in_stock",),
        "lost": ("in_stock", "assigned"),
        "in_stock": ("in_repair", "lost"),
        "disposed": ("in_stock", "in_repair", "lost"),
    }
    with store.write() as conn:
        asset = helpers.get_row(conn, "assets", asset_id)
        if asset["status"] not in allowed[to_status]:
            raise StateError(f"asset {asset_id} is {asset['status']}; cannot move to {to_status}")
        if to_status in ("lost", "disposed") and not note:
            raise ValidationError(f"marking an asset {to_status} needs a note")
        if to_status == "disposed":
            if approved_by_staff_id is None:
                raise ValidationError("disposal needs approved_by_staff_id")
            approver = helpers.active_staff(conn, approved_by_staff_id)
            if approver["role"] not in APPROVER_ROLES:
                raise RuleError("disposal approver must be a supervisor or coordinator")
            if approved_by_staff_id == asset["custodian_staff_id"]:
                raise RuleError("custodian cannot approve disposal of their own asset")
        kind = {"in_repair": "repair_started", "lost": "lost", "disposed": "disposed"}.get(
            to_status, "found" if asset["status"] == "lost" else "repair_completed"
        )
        clear_custodian = to_status in ("in_stock", "disposed")
        history.remember(conn, "assets", asset, day)
        conn.execute(
            "UPDATE assets SET status = ?,"
            " custodian_staff_id = CASE WHEN ? THEN NULL ELSE custodian_staff_id END,"
            " service_due_on = COALESCE(?, service_due_on), updated_at = ? WHERE id = ?",
            (
                to_status,
                1 if clear_custodian else 0,
                entries.iso_or_none(service_due),
                helpers.now_iso(),
                asset_id,
            ),
        )
        _event(
            conn,
            asset_id,
            kind,
            staff_id=int(asset["custodian_staff_id"]) if asset["custodian_staff_id"] else None,
            approved_by_staff_id=approved_by_staff_id,
            on=day,
            note=note,
        )
        helpers.audit(conn, actor, f"asset.{kind}", "assets", asset_id, note[:120])
        return asset_detail(conn, asset_id, as_of=day, with_events=True)


def record_service(
    store: Store,
    actor: str,
    asset_id: int,
    *,
    on: object = None,
    next_service_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    next_due = validation.optional_date(next_service_due_on, "next_service_due_on")
    if next_due is not None and next_due <= day:
        raise ValidationError("next_service_due_on must be after the service date")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        asset = helpers.fetch_status(
            conn, "assets", asset_id, "in_stock|in_repair|assigned", "asset", "; cannot service"
        )
        new_status = "in_stock" if asset["status"] == "in_repair" else str(asset["status"])
        history.remember(conn, "assets", asset, day)
        helpers.update_fields(
            conn,
            "assets",
            asset_id,
            status=new_status,
            last_service_on=day.isoformat(),
            service_due_on=helpers.keep_none(entries.iso_or_none(next_due)),
        )
        _event(
            conn, asset_id, "serviced", staff_id=None, approved_by_staff_id=None, on=day, note=note
        )
        helpers.audit(conn, actor, "asset.service", "assets", asset_id, note[:120])
        return asset_detail(conn, asset_id, as_of=day, with_events=True)


list_assets = listing.detail_lister(
    "assets|tag, id|status:str? category:str? custodian_staff_id:int? as_of:object",
    asset_detail,
    ("day;choice:status;choice:category;eq:custodian_staff_id", ASSET_STATUSES, ASSET_CATEGORIES),
)


from .asset_audits import (  # noqa: E402
    assets_report as assets_report,
    audit_detail as audit_detail,
    check_audit_item as check_audit_item,
    create_audit as create_audit,
    list_audits as list_audits,
    resolve_audit as resolve_audit,
)
