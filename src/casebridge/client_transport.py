"""Client transport assistance: prepaid voucher batches and issues.

Operations only. The clinic buys batches of bus, train, taxi or
community-transport vouchers and issues them to clients so travel
cost does not stop attendance. A batch has a fixed quantity and face
value; issued vouchers are derived from the batch, never typed in,
so a batch can never be over-issued. Each voucher resolves exactly
once (redeemed, expired, cancelled or lost) and expired stock stays
visible until swept. This is not client money, not a payment, and
not an eligibility decision: the reason a voucher was issued is
recorded for staff and never exports as a CSV register or appears in
report entries or audit details.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import expire_sweep
from .entries import Conn, Counts, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

MODES = ("bus", "train", "taxi", "community_transport", "other")
BATCH_STATUSES = validation.ACTIVE_CLOSED
VOUCHER_STATUSES = ("issued", "redeemed", "expired", "cancelled", "lost")
RESOLUTIONS = ("redeemed", "expired", "cancelled", "lost")


def _counts(conn: Conn, batch_id: int, day: date) -> Counts:
    """Voucher counts as they stood on ``day``.

    A voucher issued after the day is not in that day's counts, and
    one resolved after the day still reads issued then, so a later
    redemption does not rewrite the earlier month.
    """
    rows = conn.execute(
        "SELECT CASE WHEN resolved_on IS NOT NULL AND resolved_on > ?"
        " THEN 'issued' ELSE status END AS presented, COUNT(*) AS n"
        " FROM transport_vouchers WHERE batch_id = ? AND issued_on <= ?"
        " GROUP BY presented",
        (day.isoformat(), batch_id, day.isoformat()),
    ).fetchall()
    counts: Counts = dict.fromkeys(VOUCHER_STATUSES, 0)
    for row in rows:
        counts[str(row["presented"])] = int(row["n"])
    return counts


def _batch_flags(conn: Conn, batch: Record, day: date, batch_id: int) -> None:
    counts = _counts(conn, batch_id, day)
    issued_total = sum(counts.values())
    batch["voucher_counts"] = counts
    batch["issued_total"] = issued_total
    batch["remaining"] = helpers.row_int(batch, "quantity") - issued_total
    batch["outstanding"] = counts["issued"]
    batch["outstanding_value_cents"] = counts["issued"] * helpers.row_int(batch, "face_value_cents")
    batch["redeemed_value_cents"] = counts["redeemed"] * helpers.row_int(batch, "face_value_cents")
    batch["expired_batch"] = bool(
        batch["status"] == "active"
        and batch["expires_on"]
        and helpers.row_text(batch, "expires_on") < day.isoformat()
    )
    batch["low_stock"] = bool(
        batch["status"] == "active" and not batch["expired_batch"] and batch["remaining"] <= 2
    )


batch_detail = listing.detail_maker("transport_batches", _batch_flags, id_name="batch_id")


def add_batch(
    store: Store,
    actor: str,
    *,
    code: str,
    mode: str = "bus",
    face_value_cents: int,
    quantity: int,
    supplier_id: int | None = None,
    purchased_on: object = None,
    expires_on: object = None,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    mode = validation.require_choice(mode, "mode", MODES)
    face_value_cents = validation.require_int(face_value_cents, "face_value_cents", 1, 10_000_000)
    quantity = validation.require_int(quantity, "quantity", minimum=1, maximum=100_000)
    purchased = validation.require_not_future(
        validation.as_of_day(purchased_on, "purchased_on"), "purchased_on"
    )
    expires = validation.parse_date(expires_on, "expires_on") if expires_on is not None else None
    if expires is not None and expires < purchased:
        raise ValidationError("expires_on cannot be before purchased_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "suppliers", supplier_id)
        if conn.execute("SELECT id FROM transport_batches WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"transport batch {code} already exists")
        batch_id = helpers.insert_audited(
            conn,
            actor,
            "transport_batches",
            "transport.batch_add",
            code=code,
            mode=mode,
            face_value_cents=face_value_cents,
            quantity=quantity,
            supplier_id=supplier_id,
            purchased_on=purchased,
            expires_on=expires if expires else None,
            note=note,
            audit_detail=mode,
        )
        return batch_detail(conn, batch_id, as_of=purchased)


def close_batch(
    store: Store, actor: str, batch_id: int, *, on: object = None, note: str = ""
) -> Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        batch = batch_detail(conn, batch_id, as_of=day)
        if batch["status"] != "active":
            raise StateError(f"transport batch {batch_id} is {batch['status']}; cannot close")
        outstanding_now = _counts(conn, batch_id, date.max)["issued"]
        if outstanding_now:
            raise RuleError(
                f"transport batch {batch['code']} still has {outstanding_now}"
                " outstanding voucher(s); resolve them first"
            )
        conn.execute(
            "UPDATE transport_batches SET status = 'closed', note = ?, updated_at = ? WHERE id = ?",
            (note or helpers.row_text(batch, "note"), helpers.now_iso(), batch_id),
        )
        helpers.audit(conn, actor, "transport.batch_close", "transport_batches", batch_id, "")
        return batch_detail(conn, batch_id, as_of=day)


def _voucher_flags(conn: Conn, voucher: Record, day: date, voucher_id: int) -> None:
    batch = helpers.get_row(conn, "transport_batches", helpers.row_int(voucher, "batch_id"))
    voucher["batch_code"] = helpers.row_text(batch, "code")
    voucher["mode"] = helpers.row_text(batch, "mode")
    voucher["face_value_cents"] = helpers.row_int(batch, "face_value_cents")
    voucher["issued_by_name"] = str(
        helpers.get_row(conn, "staff", helpers.row_int(voucher, "issued_by_staff_id"))["name"]
    )
    if voucher["resolved_on"] and helpers.row_text(voucher, "resolved_on") > day.isoformat():
        voucher["status"] = "issued"
        voucher["resolved_on"] = None
    voucher["past_expiry"] = bool(
        voucher["status"] == "issued"
        and voucher["expires_on"]
        and helpers.row_text(voucher, "expires_on") < day.isoformat()
    )


voucher_detail = listing.detail_maker("transport_vouchers", _voucher_flags, id_name="voucher_id")


def issue_voucher(
    store: Store,
    actor: str,
    *,
    batch_id: int,
    person_id: int,
    issued_by_staff_id: int,
    matter_id: int | None = None,
    issued_on: object = None,
    expires_on: object = None,
    reason: str = "",
    note: str = "",
) -> Record:
    actor, issued = helpers.actor_day(actor, issued_on, "issued_on")
    validation.require_not_future(issued, "issued_on")
    expires = validation.parse_date(expires_on, "expires_on") if expires_on is not None else None
    if expires is not None and expires < issued:
        raise ValidationError("expires_on cannot be before issued_on")
    reason = validation.optional_text(reason, "reason")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        batch = batch_detail(conn, batch_id, as_of=issued)
        if batch["status"] != "active":
            raise StateError(f"transport batch {batch_id} is {batch['status']}; cannot issue")
        if batch["expired_batch"]:
            raise RuleError(f"transport batch {batch['code']} expired {batch['expires_on']}")
        if sum(_counts(conn, batch_id, date.max).values()) >= helpers.row_int(batch, "quantity"):
            raise RuleError(f"transport batch {batch['code']} has no vouchers remaining")
        helpers.get_row(conn, "persons", person_id)
        if matter_id is not None:
            matter = helpers.get_row(conn, "matters", matter_id)
            if helpers.row_int(matter, "person_id") != person_id:
                raise RuleError("matter does not belong to the person receiving the voucher")
        helpers.active_staff(conn, issued_by_staff_id)
        duplicate = conn.execute(
            "SELECT v.id FROM transport_vouchers v JOIN transport_batches b ON b.id = v.batch_id"
            " WHERE v.person_id = ? AND b.mode = ? AND v.issued_on = ? AND v.status = 'issued'",
            (person_id, batch["mode"], issued.isoformat()),
        ).fetchone()
        if duplicate:
            raise RuleError(
                "person already holds an outstanding voucher for this mode issued that day"
            )
        voucher_expires = expires or (
            date.fromisoformat(helpers.row_text(batch, "expires_on"))
            if batch["expires_on"]
            else None
        )
        voucher_id = helpers.insert_audited(
            conn,
            actor,
            "transport_vouchers",
            "transport.issue",
            batch_id=batch_id,
            person_id=person_id,
            matter_id=matter_id,
            issued_by_staff_id=issued_by_staff_id,
            issued_on=issued,
            expires_on=voucher_expires if voucher_expires else None,
            reason=reason,
            note=note,
            audit_detail=helpers.row_text(batch, "mode"),
        )
        return voucher_detail(conn, voucher_id, as_of=issued)


def resolve_voucher(
    store: Store, actor: str, voucher_id: int, *, outcome: str, on: object = None, note: str = ""
) -> Record:
    actor, outcome, day, note = helpers.transition_inputs(
        actor, outcome, RESOLUTIONS, on, note, "outcome/on/note"
    )
    validation.require_not_future(day, "on")
    if outcome in ("cancelled", "lost") and not note:
        raise ValidationError(f"recording a voucher {outcome} requires a note")
    with store.write() as conn:
        voucher = helpers.get_row(conn, "transport_vouchers", voucher_id)
        if voucher["status"] != "issued":
            raise StateError(
                f"transport voucher {voucher_id} is {voucher['status']}; cannot resolve"
            )
        if day < date.fromisoformat(helpers.row_text(voucher, "issued_on")):
            raise ValidationError("resolution date cannot be before the issued date")
        if (
            outcome == "redeemed"
            and voucher["expires_on"]
            and helpers.row_text(voucher, "expires_on") < day.isoformat()
        ):
            raise RuleError("an expired voucher cannot be redeemed; record it expired")
        helpers.update_audited(
            conn,
            actor,
            "transport_vouchers",
            voucher_id,
            "transport.resolve",
            status=outcome,
            resolved_on=day,
            note=note or helpers.row_text(voucher, "note"),
            audit_detail=outcome,
        )
        return voucher_detail(conn, voucher_id, as_of=day)


def expire_vouchers(store: Store, actor: str, *, as_of: object = None) -> Record:
    """Sweep issued vouchers past expiry to expired; returns the count."""
    actor, day = helpers.actor_day(actor, as_of, "as_of")
    validation.require_not_future(day, "as_of")
    with store.write() as conn:
        expired = expire_sweep(
            conn,
            actor,
            "transport_vouchers",
            "status = 'issued' AND expires_on IS NOT NULL AND expires_on < ?",
            day,
            "transport.expire",
            "expired",
            status="expired",
            resolved_on=day.isoformat(),
        )
        return helpers.report_dict(day, expired=len(expired))


def list_batches(
    store: Store, *, status: str | None = None, mode: str | None = None, as_of: object = None
) -> list[Record]:
    """Batches purchased by the as-of day, presented as of that day."""
    day = validation.as_of_day(as_of)
    clauses = ["purchased_on <= ?"]
    params: list[object] = [day.isoformat()]
    if status is not None:
        clauses.append("status = ?")
        params.append(validation.require_choice(status, "status", BATCH_STATUSES))
    if mode is not None:
        clauses.append("mode = ?")
        params.append(validation.require_choice(mode, "mode", MODES))
    rows = store.conn.execute(
        "SELECT id FROM transport_batches WHERE "
        + " AND ".join(clauses)
        + " ORDER BY purchased_on, code",
        params,
    ).fetchall()
    return [batch_detail(store.conn, int(row["id"]), as_of=day) for row in rows]


def list_vouchers(
    store: Store,
    *,
    status: str | None = None,
    person_id: int | None = None,
    batch_id: int | None = None,
    as_of: object = None,
) -> list[Record]:
    """Vouchers issued by the as-of day, in that day's status."""
    day = validation.as_of_day(as_of)
    if status is not None:
        validation.require_choice(status, "status", VOUCHER_STATUSES)
    clauses = ["issued_on <= ?"]
    params: list[object] = [day.isoformat()]
    if person_id is not None:
        helpers.get_row(store.conn, "persons", person_id)
        clauses.append("person_id = ?")
        params.append(person_id)
    if batch_id is not None:
        helpers.get_row(store.conn, "transport_batches", batch_id)
        clauses.append("batch_id = ?")
        params.append(batch_id)
    rows = store.conn.execute(
        "SELECT id FROM transport_vouchers WHERE "
        + " AND ".join(clauses)
        + " ORDER BY issued_on, id",
        params,
    ).fetchall()
    vouchers = [voucher_detail(store.conn, int(row["id"]), as_of=day) for row in rows]
    if status is not None:
        vouchers = [v for v in vouchers if v["status"] == status]
    return vouchers


def _transport_report_body(store: Store, day: date) -> Record:
    batches = list_batches(store, as_of=day)
    # Report entries omit reasons and notes.
    entries = helpers.project_all(
        batches,
        "batch_id=id code mode status face_value_cents quantity remaining outstanding "
        "outstanding_value_cents redeemed_value_cents expires_on expired_batch low_stock "
        "voucher_counts",
    )
    vouchers = list_vouchers(store, as_of=day)
    by_mode: dict[str, dict[str, int]] = {}
    for voucher in vouchers:
        bucket = by_mode.setdefault(
            helpers.row_text(voucher, "mode"),
            {"issued": 0, "redeemed": 0, "outstanding_value_cents": 0},
        )
        bucket["issued"] += 1
        if voucher["status"] == "redeemed":
            bucket["redeemed"] += 1
        if voucher["status"] == "issued":
            bucket["outstanding_value_cents"] += helpers.row_int(voucher, "face_value_cents")
    past_expiry = helpers.select(vouchers, "past_expiry")
    return {
        "as_of": day.isoformat(),
        "batches": entries,
        "by_mode": by_mode,
        "low_stock_batches": helpers.select(entries, "low_stock"),
        "expired_batches": helpers.select(entries, "expired_batch"),
        "past_expiry_vouchers": [
            helpers.project(v, "voucher_id=id batch_code mode expires_on") for v in past_expiry
        ],
        "totals": {
            "batches": len(entries),
            "active_batches": helpers.count(entries, "status=active"),
            "vouchers": len(vouchers),
            "outstanding": helpers.count(vouchers, "status=issued"),
            "outstanding_value_cents": helpers.total(entries, "outstanding_value_cents"),
            "redeemed": helpers.count(vouchers, "status=redeemed"),
            "redeemed_value_cents": helpers.total(entries, "redeemed_value_cents"),
            "expired": helpers.count(vouchers, "status=expired"),
            "past_expiry": len(past_expiry),
            "low_stock_batches": helpers.count(entries, "low_stock"),
        },
    }


transport_report = listing.report_maker(_transport_report_body)
