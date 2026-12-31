"""Small before-images for transitions that overwrite earlier report facts."""

import json
from datetime import date, datetime, timezone

from . import helpers, validation
from .entries import Conn, Record, Row
from .errors import ValidationError

# Only operational state. Never copy descriptions, personal details or free text.
_FIELDS = {
    "status",
    "sent_on",
    "delivered_on",
    "checked_on",
    "completed_on",
    "done_on",
    "result",
    "cost_cents",
    "custodian_staff_id",
    "service_due_on",
    "condition",
    "settled_on",
    "amount_settled_cents",
    "annual_cost_cents",
    "licence_seats",
    "licence_renewal_on",
    "revoked_on",
    "postage_cents",
    "actual_cost_cents",
    "actual_cents",
    "conflict_status",
    "closed_on",
    "opened_on",
    "due_on",
    "owner_id",
    "staff_id",
    "published_on",
    "active",
    "issue_area",
    "starts_on",
    "ends_on",
    "reporting_due_on",
    "updated_at",
    "paid_on",
    "decided_on",
    "submitted_on",
    "locked_on",
    "approved_by_staff_id",
    "decided_by_staff_id",
    "reversed_decision",
    "decision_reversed_on",
    "payment_reversed_on",
    "last_flushed_on",
    "last_calibrated_on",
    "instalments_paid",
    "next_due_on",
    "ordered_on",
    "received_on",
    "refunded_on",
    "thanked_on",
    "cancelled_on",
    "approved_on",
    "disputed_on",
    "dispute_returned_on",
    "notice_given_on",
    "ended_on",
}


def _tracked(key: str) -> bool:
    return key in _FIELDS or (key.startswith("last_") and key.endswith("_on"))


def _stamp(when: date) -> str:
    if isinstance(when, datetime):
        return when.astimezone(timezone.utc).isoformat()
    return when.isoformat()


def remember(conn: Conn, table: str, row: Row | Record, day: date | None = None) -> None:
    effective = day or validation.today()
    # A case first entered and processed on the same desk day needs
    # no extra snapshot. Earlier receipt alone means a new intake.
    if table in ("intakes", "documents", "appointments", "deadlines") and (
        row["created_at"][:10] == effective.isoformat()
    ):
        return
    if conn.execute(
        "SELECT 1 FROM status_changes WHERE register=? AND row_id=? AND changed_on=?",
        (table, row["id"], _stamp(effective)),
    ).fetchone():
        return
    values = {key: row[key] for key in row.keys() if _tracked(key)}
    helpers.insert_created(
        conn,
        "status_changes",
        register=table,
        row_id=row["id"],
        previous_values=json.dumps(values),
        changed_on=_stamp(effective),
    )


def restore(conn: Conn, table: str, row: Record, day: date) -> None:
    """The first later transition holds the state at this day's close."""
    if not isinstance(day, datetime) and day >= validation.today():
        return
    if table == "intakes" and row["created_at"][:10] > day.isoformat():
        row.update(status="new", conflict_status="unchecked")
        return
    # An outcome can be entered with its actual date after an undated
    # intermediate step was recorded. Undo only the suffix of changes
    # following the last known event by this cut-off.
    change = conn.execute(
        "SELECT previous_values FROM status_changes WHERE register=? AND row_id=? "
        "AND id > (SELECT COALESCE(MAX(id),0) FROM status_changes "
        "WHERE register=? AND row_id=? AND changed_on <= ?) ORDER BY id LIMIT 1",
        (table, row["id"], table, row["id"], _stamp(day)),
    ).fetchone()
    if change:
        values = json.loads(change[0])
        row.update({k: v for k, v in values.items() if _tracked(k) and k in row})


def check_import(value: str, where: str) -> None:
    """Accept only the scalar operational fields written by remember()."""
    try:
        fields = json.loads(value)
    except (ValueError, RecursionError) as exc:
        raise ValidationError(f"{where} must contain a valid status record") from exc
    if not isinstance(fields, dict) or not fields:
        raise ValidationError(f"{where} must contain a status record")
    for field, previous in fields.items():
        if not _tracked(field):
            raise ValidationError(f"{where} contains an unknown status field")
        if previous is None:
            continue
        numeric = field.endswith(("_id", "_cents")) or field in (
            "licence_seats",
            "active",
            "instalments_paid",
        )
        if type(previous) is not (int if numeric else str):
            raise ValidationError(f"{where} contains an invalid value for {field}")
        if field.endswith("_on"):
            validation.parse_date(previous, f"{where}.{field}")
