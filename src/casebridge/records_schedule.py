"""Retention schedule reviews and witnessed destruction batches.

Retention policies and items already exist; this module adds the
governance around them. The schedule itself is reviewed on a
cycle: every active policy gets a keep/amend/retire decision, and
amendments apply when the review completes. Destruction happens
in approved batches with a witness who is not the approver, each
destroyed item lands in an immutable log, and the batch carries a
certificate reference whose fingerprint can be re-verified from
the log. A legal hold placed after approval still blocks the
batch until that item is excluded with a reason.
"""

import hashlib

from . import entries, helpers, listing, retention, validation
from .errors import RuleError, StateError
from .store import Store

POLICY_DECISIONS = ("keep", "amend", "retire")
BATCH_STATUSES = ("planned", "approved", "completed", "cancelled")


def start_schedule_review(
    store: Store,
    actor: str,
    *,
    reviewed_on: object = None,
    reviewer_staff_id: int | None = None,
    next_review_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, reviewed_on, "reviewed_on")
    validation.require_not_future(day, "reviewed_on")
    next_day = (
        validation.parse_date(next_review_on, "next_review_on")
        if next_review_on is not None
        else None
    )
    if next_day and next_day <= day:
        raise RuleError("next_review_on must be after reviewed_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        open_review = conn.execute(
            "SELECT id FROM schedule_reviews WHERE status = 'open'"
        ).fetchone()
        if open_review:
            raise RuleError(f"schedule review {open_review['id']} is already open")
        if reviewer_staff_id is not None:
            reviewer = helpers.get_row(conn, "staff", reviewer_staff_id)
            if not reviewer["active"]:
                raise RuleError(f"reviewer {reviewer_staff_id} is inactive")
        review_id = helpers.insert_fields(
            conn,
            "schedule_reviews",
            "reviewed_on reviewer_staff_id next_review_on note",
            (day.isoformat(), reviewer_staff_id, next_day.isoformat() if next_day else None, note),
        )
        helpers.audit(
            conn, actor, "records.review_start", "schedule_reviews", review_id, day.isoformat()
        )
        return review_detail(conn, review_id)


def review_detail(conn: entries.Conn, review_id: int) -> entries.Record:
    review = helpers.row_dict(helpers.get_row(conn, "schedule_reviews", review_id))
    review["decisions"] = helpers.select_rows(
        conn, "schedule_policy_reviews WHERE review_id = ? ORDER BY record_type", (review_id,)
    )
    active_types = [
        str(r["record_type"])
        for r in conn.execute(
            "SELECT record_type FROM retention_policies WHERE active = 1 ORDER BY record_type"
        ).fetchall()
    ]
    decided = {str(d["record_type"]) for d in review["decisions"]}
    review["policies_awaiting_decision"] = [t for t in active_types if t not in decided]
    return review


def record_policy_decision(
    store: Store,
    actor: str,
    *,
    review_id: int,
    record_type: str,
    decision: str = "keep",
    rationale: str = "",
    new_retain_months: int | None = None,
    new_action: str = "",
) -> entries.Record:
    actor, record_type = helpers.actor_choice(
        actor, record_type, "record_type", validation.RETENTION_RECORD_TYPES
    )
    decision = validation.require_choice(decision, "decision", POLICY_DECISIONS)
    rationale = validation.optional_text(rationale, "rationale")
    if new_action:
        new_action = validation.require_choice(
            new_action, "new_action", validation.RETENTION_ACTIONS
        )
    if new_retain_months is not None:
        new_retain_months = validation.require_int(new_retain_months, "new_retain_months", 0, 1200)
    if decision == "amend" and new_retain_months is None and not new_action:
        raise RuleError("an amend decision must change retain months and/or action")
    if decision in ("amend", "retire") and not rationale:
        raise RuleError(f"a {decision} decision requires a rationale")
    with store.write() as conn:
        review = helpers.get_row(conn, "schedule_reviews", review_id)
        if review["status"] != "open":
            raise StateError(f"schedule review {review_id} is {review['status']}")
        policy = conn.execute(
            "SELECT * FROM retention_policies WHERE record_type = ? AND active = 1", (record_type,)
        ).fetchone()
        if policy is None:
            raise RuleError(f"no active retention policy for {record_type}")
        conn.execute(
            "INSERT INTO schedule_policy_reviews (review_id, record_type, decision, rationale,"
            " new_retain_months, new_action, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (review_id, record_type) DO UPDATE SET decision = excluded.decision,"
            " rationale = excluded.rationale, new_retain_months = excluded.new_retain_months,"
            " new_action = excluded.new_action",
            (
                review_id,
                record_type,
                decision,
                rationale,
                new_retain_months,
                new_action,
                helpers.now_iso(),
            ),
        )
        helpers.audit(
            conn,
            actor,
            "records.policy_decision",
            "schedule_reviews",
            review_id,
            f"{record_type}:{decision}",
        )
        return review_detail(conn, review_id)


def complete_schedule_review(
    store: Store,
    actor: str,
    review_id: int,
    *,
    completed_on: object = None,
    next_review_on: object = None,
) -> entries.Record:
    """Apply keep/amend/retire decisions; every active policy needs one."""
    actor, day = helpers.actor_day(actor, completed_on, "completed_on")
    validation.require_not_future(day, "completed_on")
    with store.write() as conn:
        review = helpers.get_row(conn, "schedule_reviews", review_id)
        if review["status"] != "open":
            raise StateError(f"schedule review {review_id} is already {review['status']}")
        detail = review_detail(conn, review_id)
        if detail["policies_awaiting_decision"]:
            raise RuleError(
                "policies awaiting a decision: " + ", ".join(detail["policies_awaiting_decision"])
            )
        if not detail["decisions"]:
            raise RuleError("a schedule review with no policies cannot complete")
        for decision in detail["decisions"]:
            if decision["decision"] == "retire":
                conn.execute(
                    "UPDATE retention_policies SET active = 0, updated_at = ?"
                    " WHERE record_type = ?",
                    (helpers.now_iso(), decision["record_type"]),
                )
            elif decision["decision"] == "amend":
                policy = conn.execute(
                    "SELECT * FROM retention_policies WHERE record_type = ?",
                    (decision["record_type"],),
                ).fetchone()
                conn.execute(
                    "UPDATE retention_policies SET retain_months = ?, action = ?,"
                    " updated_at = ? WHERE record_type = ?",
                    (
                        decision["new_retain_months"]
                        if decision["new_retain_months"] is not None
                        else policy["retain_months"],
                        decision["new_action"] or policy["action"],
                        helpers.now_iso(),
                        decision["record_type"],
                    ),
                )
        next_day = (
            validation.parse_date(next_review_on, "next_review_on")
            if next_review_on is not None
            else retention.add_months(day, 12)
        )
        helpers.update_fields(
            conn,
            "schedule_reviews",
            review_id,
            "status completed_on next_review_on",
            ("completed", day.isoformat(), next_day.isoformat()),
        )
        helpers.audit(conn, actor, "records.review_complete", "schedule_reviews", review_id)
        return review_detail(conn, review_id)


list_schedule_reviews = listing.detail_lister(
    "schedule_reviews|reviewed_on DESC, id DESC|", review_detail
)


def batch_detail(conn: entries.Conn, batch_id: int) -> entries.Record:
    batch = helpers.row_dict(helpers.get_row(conn, "destruction_batches", batch_id))
    batch["items"] = helpers.rows_dict(
        conn.execute(
            "SELECT bi.*, ri.record_type, ri.entity_id, ri.retain_until, ri.legal_hold,"
            " ri.status AS item_status FROM destruction_batch_items bi"
            " JOIN retention_items ri ON ri.id = bi.retention_item_id"
            " WHERE bi.batch_id = ? ORDER BY bi.id",
            (batch_id,),
        ).fetchall()
    )
    batch["pending_items"] = sum(1 for i in batch["items"] if i["status"] == "pending")
    batch["destroyed_items"] = sum(1 for i in batch["items"] if i["status"] == "destroyed")
    return batch


def create_batch(
    store: Store, actor: str, *, title: str, scheduled_on: object, method: str = ""
) -> entries.Record:
    actor, title = helpers.actor_text(actor, title, "title")
    day = validation.parse_date(scheduled_on, "scheduled_on")
    method = validation.optional_text(method, "method")
    with store.write() as conn:
        batch_id = helpers.insert_fields(
            conn,
            "destruction_batches",
            "title scheduled_on method",
            (title, day.isoformat(), method),
        )
        helpers.audit(conn, actor, "records.batch_create", "destruction_batches", batch_id, title)
        return batch_detail(conn, batch_id)


def add_batch_item(
    store: Store, actor: str, *, batch_id: int, retention_item_id: int
) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        batch = helpers.get_row(conn, "destruction_batches", batch_id)
        if batch["status"] != "planned":
            raise StateError(f"batch {batch_id} is {batch['status']}; items join planned batches")
        item = helpers.get_row(conn, "retention_items", retention_item_id)
        if item["status"] == "destroyed":
            raise RuleError(f"retention item {retention_item_id} is already destroyed")
        if item["legal_hold"]:
            raise RuleError(f"retention item {retention_item_id} is on legal hold")
        if item["retain_until"] > batch["scheduled_on"]:
            raise RuleError(
                f"retention runs until {item['retain_until']}, after the batch date"
                f" {batch['scheduled_on']}"
            )
        elsewhere = conn.execute(
            "SELECT bi.batch_id FROM destruction_batch_items bi"
            " JOIN destruction_batches b ON b.id = bi.batch_id"
            " WHERE bi.retention_item_id = ? AND bi.status = 'pending'"
            " AND b.status IN ('planned', 'approved')",
            (retention_item_id,),
        ).fetchone()
        if elsewhere:
            raise RuleError(
                f"retention item {retention_item_id} is already in batch {elsewhere['batch_id']}"
            )
        cur = conn.execute(
            "INSERT INTO destruction_batch_items (batch_id, retention_item_id, created_at)"
            " VALUES (?, ?, ?)",
            (batch_id, retention_item_id, helpers.now_iso()),
        )
        helpers.audit(
            conn,
            actor,
            "records.batch_item_add",
            "destruction_batches",
            batch_id,
            f"item={retention_item_id}",
        )
        return helpers.row_dict(
            helpers.get_row(conn, "destruction_batch_items", helpers.last_id(cur))
        )


def exclude_batch_item(
    store: Store, actor: str, batch_item_id: int, *, reason: str
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    with store.write() as conn:
        batch_item = helpers.get_row(conn, "destruction_batch_items", batch_item_id)
        batch = helpers.get_row(conn, "destruction_batches", int(batch_item["batch_id"]))
        if batch["status"] not in ("planned", "approved"):
            raise StateError(f"batch {batch['id']} is {batch['status']}")
        if batch_item["status"] != "pending":
            raise StateError(f"batch item {batch_item_id} is {batch_item['status']}")
        # destruction_batch_items has no updated_at column; raw update.
        conn.execute(
            "UPDATE destruction_batch_items SET status = 'excluded', exclusion_reason = ?"
            " WHERE id = ?",
            (reason, batch_item_id),
        )
        helpers.audit(
            conn,
            actor,
            "records.batch_item_exclude",
            "destruction_batches",
            int(batch["id"]),
            reason,
        )
        return helpers.row_dict(helpers.get_row(conn, "destruction_batch_items", batch_item_id))


def approve_batch(
    store: Store,
    actor: str,
    batch_id: int,
    *,
    approved_by_staff_id: int,
    approved_on: object = None,
    method: str = "",
) -> entries.Record:
    actor, day = helpers.actor_day(actor, approved_on, "approved_on")
    validation.require_not_future(day, "approved_on")
    method = validation.optional_text(method, "method")
    with store.write() as conn:
        batch = helpers.get_row(conn, "destruction_batches", batch_id)
        if batch["status"] != "planned":
            raise StateError(f"batch {batch_id} is {batch['status']}")
        detail = batch_detail(conn, batch_id)
        if not detail["pending_items"]:
            raise RuleError("a destruction batch needs at least one pending item to approve")
        final_method = method or batch["method"]
        if not final_method:
            raise RuleError("approving a destruction batch requires a destruction method")
        approver = helpers.get_row(conn, "staff", approved_by_staff_id)
        if not approver["active"]:
            raise RuleError(f"approver {approved_by_staff_id} is inactive")
        helpers.update_fields(
            conn,
            "destruction_batches",
            batch_id,
            "status approved_by_staff_id approved_on method",
            ("approved", approved_by_staff_id, day.isoformat(), final_method),
        )
        helpers.audit(conn, actor, "records.batch_approve", "destruction_batches", batch_id)
        return batch_detail(conn, batch_id)


def _certificate_ref(batch_id: int, log_lines: entries.StrList) -> str:
    digest = hashlib.sha256("\n".join([f"batch:{batch_id}", *log_lines]).encode()).hexdigest()
    return f"CB-DEST-{batch_id:04d}-{digest[:10]}"


def _log_line(row: entries.Record) -> str:
    return (
        f"{row['retention_item_id']}:{row['record_type']}:{row['entity_id']}"
        f":{row['destroyed_on']}:{row['method']}"
    )


def complete_batch(
    store: Store, actor: str, batch_id: int, *, witness_staff_id: int, completed_on: object = None
) -> entries.Record:
    """Destroy every pending item, log it, and issue the certificate."""
    actor, day = helpers.actor_day(actor, completed_on, "completed_on")
    validation.require_not_future(day, "completed_on")
    with store.write() as conn:
        batch = helpers.get_row(conn, "destruction_batches", batch_id)
        if batch["status"] != "approved":
            raise StateError(f"batch {batch_id} is {batch['status']}, not approved")
        if witness_staff_id == batch["approved_by_staff_id"]:
            raise RuleError("the witness must not be the approver")
        witness = helpers.get_row(conn, "staff", witness_staff_id)
        if not witness["active"]:
            raise RuleError(f"witness {witness_staff_id} is inactive")
        detail = batch_detail(conn, batch_id)
        pending = [i for i in detail["items"] if i["status"] == "pending"]
        if not pending:
            raise RuleError("batch has no pending items left to destroy")
        for item in pending:
            if item["legal_hold"]:
                raise RuleError(
                    f"retention item {item['retention_item_id']} went on legal hold;"
                    " exclude it before completing the batch"
                )
            if item["item_status"] == "destroyed":
                raise RuleError(f"retention item {item['retention_item_id']} was already destroyed")
        log_rows: list[entries.Record] = []
        for item in pending:
            retention.destroy_item(
                store,
                actor,
                int(item["retention_item_id"]),
                destroyed_on=day,
                method=str(batch["method"]),
                approved_by=int(batch["approved_by_staff_id"]),
            )
            log_rows.append(
                {
                    "retention_item_id": int(item["retention_item_id"]),
                    "record_type": item["record_type"],
                    "entity_id": int(item["entity_id"]),
                    "destroyed_on": day.isoformat(),
                    "method": batch["method"],
                }
            )
        log_rows.sort(key=lambda r: int(r["retention_item_id"]))
        certificate = _certificate_ref(batch_id, [_log_line(r) for r in log_rows])
        for row in log_rows:
            helpers.insert_created(
                conn,
                "destruction_log",
                batch_id=batch_id,
                retention_item_id=row["retention_item_id"],
                record_type=row["record_type"],
                entity_id=row["entity_id"],
                destroyed_on=row["destroyed_on"],
                method=row["method"],
                approved_by_staff_id=batch["approved_by_staff_id"],
                witness_staff_id=witness_staff_id,
                certificate_ref=certificate,
            )
        conn.execute(
            "UPDATE destruction_batch_items SET status = 'destroyed'"
            " WHERE batch_id = ? AND status = 'pending'",
            (batch_id,),
        )
        helpers.update_fields(
            conn,
            "destruction_batches",
            batch_id,
            "status witness_staff_id completed_on certificate_ref",
            ("completed", witness_staff_id, day.isoformat(), certificate),
        )
        helpers.audit(
            conn, actor, "records.batch_complete", "destruction_batches", batch_id, certificate
        )
        return batch_detail(conn, batch_id)


def _cancel_batch_body(
    conn: entries.Conn, batch: entries.Record, batch_id: int
) -> tuple[entries.Record, str]:
    if batch["status"] not in ("planned", "approved"):
        raise StateError(f"batch {batch_id} is {batch['status']}")
    return {"status": "cancelled"}, ""


cancel_batch = listing.cancel_maker(
    "destruction_batches", "records.batch_cancel", batch_detail, _cancel_batch_body
)


list_batches = listing.detail_lister(
    "destruction_batches|scheduled_on, id|status:str?",
    batch_detail,
    ("choice:status", BATCH_STATUSES),
)
