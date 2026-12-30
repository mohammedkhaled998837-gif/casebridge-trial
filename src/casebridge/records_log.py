"""Destruction log, certificate verification and retention forecast."""

from datetime import date

from . import entries, helpers, listing, retention, validation
from .errors import StateError
from .records_schedule import (
    BATCH_STATUSES,
    _certificate_ref,
    _log_line,
    list_batches,
    list_schedule_reviews,
)
from .store import Store


def backfill_destruction_log(store: Store, actor: str) -> entries.Record:
    """Log items destroyed before batches existed, from their own record."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        rows = conn.execute(
            "SELECT ri.* FROM retention_items ri"
            " LEFT JOIN destruction_log dl ON dl.retention_item_id = ri.id"
            " WHERE ri.status = 'destroyed' AND dl.id IS NULL"
        ).fetchall()
        for row in rows:
            conn.execute(
                "INSERT INTO destruction_log (batch_id, retention_item_id, record_type,"
                " entity_id, destroyed_on, method, approved_by_staff_id, created_at)"
                " VALUES (NULL, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["record_type"],
                    row["entity_id"],
                    row["destroyed_on"] or row["updated_at"][:10],
                    row["destruction_method"],
                    row["approved_by"],
                    helpers.now_iso(),
                ),
            )
        if rows:
            helpers.audit(
                conn, actor, "records.log_backfill", "destruction_log", 0, f"rows={len(rows)}"
            )
        return {"backfilled": len(rows)}


list_destruction_log = listing.row_lister(
    "destruction_log|destroyed_on, retention_item_id|batch_id:int? record_type:str?",
    "*",
    (
        ("parent", "batch_id", "batch_id", "destruction_batches"),
        ("choice", "record_type", "record_type", validation.RETENTION_RECORD_TYPES),
    ),
)


def verify_certificate(store: Store, batch_id: int) -> entries.Record:
    batch = helpers.get_row(store.conn, "destruction_batches", batch_id)
    if batch["status"] != "completed":
        raise StateError(f"batch {batch_id} is {batch['status']}; no certificate yet")
    log = list_destruction_log(store, batch_id=batch_id)
    recomputed = _certificate_ref(batch_id, [_log_line(row) for row in log])
    return {
        "batch_id": batch_id,
        "certificate_ref": batch["certificate_ref"],
        "recomputed_ref": recomputed,
        "valid": recomputed == batch["certificate_ref"],
        "items": len(log),
    }


def retention_forecast(store: Store, *, as_of: object = None, months: int = 12) -> entries.Record:
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    months = validation.require_int(months, "months", minimum=1, maximum=60)
    horizon = retention.add_months(day, months)
    rows = store.conn.execute(
        "SELECT ri.record_type, ri.retain_until, ri.legal_hold, p.action AS policy_action"
        " FROM retention_items ri"
        " LEFT JOIN retention_policies p ON p.record_type = ri.record_type"
        " WHERE ri.status IN ('retained', 'archived')"
        " AND NOT (ri.status = 'archived' AND p.action = 'archive')"
    ).fetchall()
    buckets: dict[str, entries.Record] = {}
    overdue = 0
    held = 0
    for row in rows:
        if row["legal_hold"]:
            held += 1
            continue
        retain_until = str(row["retain_until"])
        if retain_until <= day.isoformat():
            overdue += 1
            continue
        if retain_until > horizon.isoformat():
            continue
        bucket = buckets.setdefault(
            retain_until[:7],
            {"month": retain_until[:7], "total": 0, "by_type": {}, "by_action": {}},
        )
        bucket["total"] += 1
        bucket["by_type"][row["record_type"]] = bucket["by_type"].get(row["record_type"], 0) + 1
        action = row["policy_action"] or "review"
        bucket["by_action"][action] = bucket["by_action"].get(action, 0) + 1
    return {
        "as_of": day.isoformat(),
        "months": months,
        "overdue_now": overdue,
        "on_legal_hold": held,
        "by_month": [buckets[key] for key in sorted(buckets)],
    }


def _records_report_body(store: Store, day: date) -> entries.Record:
    reviews = list_schedule_reviews(store)
    completed = entries.select(reviews, "status=completed")
    last = completed[0] if completed else None
    next_due = last["next_review_on"] if last else None
    batches = list_batches(store)
    log = list_destruction_log(store)
    by_type = helpers.group_entries(log, "record_type")
    due_unbatched = int(
        store.conn.execute(
            "SELECT COUNT(*) AS n FROM retention_items ri"
            " LEFT JOIN retention_policies p ON p.record_type = ri.record_type"
            " WHERE ri.status IN ('retained', 'archived')"
            " AND NOT (ri.status = 'archived' AND p.action = 'archive')"
            " AND ri.legal_hold = 0 AND ri.retain_until <= ?"
            " AND NOT EXISTS (SELECT 1 FROM destruction_batch_items bi"
            " JOIN destruction_batches b ON b.id = bi.batch_id"
            " WHERE bi.retention_item_id = ri.id AND bi.status = 'pending'"
            " AND b.status IN ('planned', 'approved'))",
            (day.isoformat(),),
        ).fetchone()["n"]
    )
    return {
        "as_of": day.isoformat(),
        "schedule_review": {
            "open_review_id": next((r["id"] for r in reviews if r["status"] == "open"), None),
            "last_completed_on": last["completed_on"] if last else None,
            "next_review_on": next_due,
            "review_overdue": bool(next_due and next_due < day.isoformat()),
            "never_reviewed": last is None,
        },
        "batches_by_status": {
            status: sum(1 for b in batches if b["status"] == status) for status in BATCH_STATUSES
        },
        "due_items_not_in_batch": due_unbatched,
        "destruction_log": {"total": len(log), "by_record_type": by_type},
        "forecast": retention_forecast(store, as_of=day),
    }


records_report = listing.report_maker(_records_report_body)
