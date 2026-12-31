"""Equipment stocktake audits and the assets report."""

from datetime import date

from . import entries, helpers, history, listing, validation
from .assets import list_assets
from .errors import RuleError, StateError, ValidationError
from .store import Store

ASSET_STATUSES = ("in_stock", "assigned", "in_repair", "lost", "disposed")
AUDIT_STATUSES = validation.COMPLETION_STATUSES


def _audit_flags(conn: entries.Conn, record: entries.Record, day: date, audit_id: int) -> None:
    items = helpers.rows_dict(
        conn.execute(
            "SELECT i.*, a.tag AS asset_tag, a.name AS asset_name, a.status AS asset_status"
            " FROM asset_audit_items i JOIN assets a ON a.id = i.asset_id"
            " WHERE i.audit_id = ? ORDER BY a.tag",
            (audit_id,),
        ).fetchall()
    )
    history.restore(conn, "asset_audits", record, day)
    if record["completed_on"] and record["completed_on"] > day.isoformat():
        record.update(status="open", completed_on=None)
    for item in items:
        if item["checked_on"] and item["checked_on"] > day.isoformat():
            item.update(result="pending", checked_on=None, note="")
        status = {"id": item["asset_id"], "status": item["asset_status"]}
        history.restore(conn, "assets", status, day)
        item["asset_status"] = status["status"]
    record["items"] = items
    record["item_count"] = len(items)
    record["checked_count"] = helpers.count(items, "result!=pending")
    record["discrepancies"] = helpers.select(items, "result=missing|damaged")
    record["overdue"] = record["status"] == "open" and helpers.row_date(record, "due_on") < day


audit_detail = listing.detail_maker("asset_audits", _audit_flags, id_name="audit_id")


def create_audit(
    store: Store,
    actor: str,
    *,
    title: str,
    lead_staff_id: int,
    due_on: object,
    started_on: object = None,
) -> entries.Record:
    """Open a stocktake snapshotting every non-disposed asset."""
    actor, title = helpers.actor_text(actor, title, "title")
    due = validation.parse_date(due_on, "due_on")
    started = (
        validation.parse_date(started_on, "started_on") if started_on is not None else date.today()
    )
    validation.require_not_future(started, "started_on")
    if due < started:
        raise ValidationError("due_on cannot precede started_on")
    with store.write() as conn:
        helpers.active_staff(conn, lead_staff_id)
        asset_ids = [
            int(r[0])
            for r in conn.execute(
                "SELECT id FROM assets WHERE status != 'disposed' ORDER BY id"
            ).fetchall()
        ]
        if not asset_ids:
            raise RuleError("no live assets to audit")
        audit_id = helpers.insert_fields(
            conn,
            "asset_audits",
            title=title,
            lead_staff_id=lead_staff_id,
            started_on=started.isoformat(),
            due_on=due.isoformat(),
        )
        for asset_id in asset_ids:
            helpers.insert_fields(conn, "asset_audit_items", audit_id=audit_id, asset_id=asset_id)
        helpers.audit(
            conn, actor, "asset.audit.create", "asset_audits", audit_id, f"items={len(asset_ids)}"
        )
        return audit_detail(conn, audit_id, as_of=started)


def check_audit_item(
    store: Store, actor: str, item_id: int, *, result: str, on: object = None, note: str = ""
) -> entries.Record:
    actor, result, day, note = helpers.transition_inputs(
        actor, result, ("seen", "missing", "damaged"), on, note, "result/on/note"
    )
    validation.require_not_future(day, "on")
    if result == "damaged" and not note:
        raise ValidationError("a damaged result needs a note")
    with store.write() as conn:
        item = helpers.get_row(conn, "asset_audit_items", item_id)
        record = helpers.get_row(conn, "asset_audits", int(item["audit_id"]))
        if record["status"] != "open":
            raise StateError(f"asset audit {record['id']} is {record['status']}")
        helpers.update_audited(
            conn,
            actor,
            "asset_audit_items",
            item_id,
            "asset.audit.check",
            result=result,
            checked_on=day.isoformat(),
            note=note,
            audit_detail=result,
        )
        return audit_detail(conn, int(item["audit_id"]), as_of=day)


def resolve_audit(
    store: Store, actor: str, audit_id: int, *, status: str, on: object = None, note: str = ""
) -> entries.Record:
    actor, status, day, note = helpers.transition_inputs(
        actor, status, ("completed", "cancelled"), on, note, "status/on/note"
    )
    validation.require_not_future(day, "on")
    if status == "cancelled" and not note:
        raise ValidationError("cancelling a stocktake needs a note")
    with store.write() as conn:
        record = helpers.fetch_status(conn, "asset_audits", audit_id, "open", "asset audit")
        history.remember(conn, "asset_audits", record, day)
        if status == "completed":
            pending = helpers.row_count(
                conn, "asset_audit_items WHERE audit_id = ? AND result = 'pending'", (audit_id,)
            )
            if pending:
                raise RuleError(f"{pending} asset(s) still unchecked in this stocktake")
        helpers.update_audited(
            conn,
            actor,
            "asset_audits",
            audit_id,
            f"asset.audit.{status}",
            status=status,
            completed_on=day.isoformat() if status == "completed" else None,
            note=note,
            audit_detail=note[:120],
        )
        return audit_detail(conn, audit_id, as_of=day)


list_audits = listing.detail_lister(
    "asset_audits|due_on, id|status:str? as_of:object",
    audit_detail,
    ("day;choice:status", AUDIT_STATUSES),
)


def _assets_report_body(store: Store, day: date) -> entries.Record:
    assets = list_assets(store, as_of=day)
    live = helpers.select(assets, "status!=disposed")
    audits = list_audits(store, as_of=day)
    open_audits = helpers.select(audits, "status=open")
    by_status = {s: sum(1 for a in assets if a["status"] == s) for s in ASSET_STATUSES}
    return {
        "as_of": day.isoformat(),
        "totals": {
            "assets": len(assets),
            "live": len(live),
            **by_status,
            "live_value_cents": helpers.total(live, "purchase_cents"),
            "service_overdue": helpers.count(live, "service_overdue"),
            "service_due_30d": helpers.count(live, "service_due_soon"),
            "warranty_expiring_30d": helpers.count(live, "warranty_expiring_soon"),
            "open_audits": len(open_audits),
            "overdue_audits": helpers.count(open_audits, "overdue"),
            "unchecked_audit_items": sum(
                int(a["item_count"]) - int(a["checked_count"]) for a in open_audits
            ),
            "audit_discrepancies": sum(len(a["discrepancies"]) for a in audits),
        },
        "service_overdue": helpers.select(live, "service_overdue"),
        "lost": helpers.select(assets, "status=lost"),
        "open_audits": open_audits,
        "assets": assets,
    }


assets_report = listing.report_maker(_assets_report_body)
