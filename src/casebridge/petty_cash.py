"""Petty cash floats, transactions and independent reconciliations.

Operations only. A float is small office cash held by a named
custodian up to a configured limit; client money is never recorded
here. The balance is derived from recorded transactions (top-ups and
refunds add, spends subtract), a spend can never take the float below
zero, and a top-up can never take it above its limit. Reconciliation
is an independent count by someone other than the custodian: the
expected balance is snapshotted, any variance stays visible until it
is resolved with a note, and a float cannot close with cash in it or
an unresolved variance. Transaction descriptions and receipt
references never export as a CSV register.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .corrections import correct_transaction as correct_transaction, manual_link
from .errors import RuleError, StateError, ValidationError
from .store import Store

FLOAT_STATUSES = validation.ACTIVE_CLOSED
TRANSACTION_KINDS = ("top_up", "spend", "refund")
CATEGORIES = tuple("postage travel stationery refreshments cleaning client_expenses other".split())


def _balance(conn: entries.Conn, float_id: int, as_of: date | None = None) -> int:
    # A balance as of a day counts movements up to that day only:
    # [start, as_of] by occurred date, never a later movement.
    # A void dated after the as-of day has not happened yet on
    # that day, so the transaction still counts then; an old
    # void with no recorded day stays out of every balance.
    day = as_of.isoformat() if as_of else None
    row = conn.execute(
        "SELECT COALESCE(SUM(CASE kind WHEN 'spend' THEN -amount_cents"
        " ELSE amount_cents END), 0) FROM petty_transactions"
        " WHERE float_id = ?"
        " AND (status = 'recorded'"
        " OR (status = 'void' AND voided_on IS NOT NULL AND ? IS NOT NULL AND voided_on > ?))"
        " AND (? IS NULL OR COALESCE(posted_on, occurred_on) <= ?)",
        (float_id, day, day, day, day),
    ).fetchone()
    return int(row[0])


def _check_timeline(
    conn: entries.Conn, float_id: int, day: date, delta_cents: int, limit_cents: int | None
) -> None:
    """A dated movement must fit the whole timeline from its day on.

    Checking only today's balance lets a spend dated before its
    top-up through, leaving that earlier day below zero, and a
    backdated top-up can push an earlier day over the limit even
    when today fits. The movement shifts every balance from its
    day onward by the same amount, so each later movement day is
    checked with the shift applied.
    """
    rows = conn.execute(
        "SELECT COALESCE(posted_on, occurred_on) FROM petty_transactions WHERE float_id = ?"
        " UNION SELECT voided_on FROM petty_transactions"
        " WHERE float_id = ? AND voided_on IS NOT NULL",
        (float_id, float_id),
    ).fetchall()
    days = sorted(
        {day} | {date.fromisoformat(str(r[0])) for r in rows if str(r[0]) > day.isoformat()}
    )
    for check_day in days:
        balance = _balance(conn, float_id, as_of=check_day) + delta_cents
        if balance < 0:
            raise RuleError(
                f"movement on {day.isoformat()} would take the float to {balance} cents"
                f" on {check_day.isoformat()}; a float cannot go below zero"
            )
        if limit_cents is not None and balance > limit_cents:
            raise RuleError(
                f"movement on {day.isoformat()} would take the float to {balance} cents"
                f" on {check_day.isoformat()}, above its limit {limit_cents}"
            )


def _float_flags(conn: entries.Conn, petty: entries.Record, day: date, float_id: int) -> None:
    petty["custodian_name"] = helpers.row_name(conn, "staff", petty["custodian_staff_id"])
    if petty["premises_id"] is not None:
        petty["premises_name"] = helpers.row_name(conn, "premises", petty["premises_id"])
    else:
        petty["premises_name"] = None
    end = day.isoformat()
    if petty["closed_on"] and petty["closed_on"] > end:
        petty.update(status="active", closed_on=None)
    petty["balance_cents"] = _balance(conn, float_id, as_of=day)
    transactions = helpers.child_rows(conn, "petty_transactions|float_id|occurred_on, id", float_id)
    transactions = [t for t in transactions if (t["posted_on"] or t["occurred_on"]) <= end]
    for txn in transactions:
        if txn["status"] == "void" and txn["voided_on"] and str(txn["voided_on"]) > day.isoformat():
            txn.update(status="recorded", voided_on=None, void_reason="")
    petty.update(transactions=transactions, transaction_count=len(transactions))
    reconciliations = helpers.child_rows(
        conn, "petty_reconciliations|float_id|counted_on, id", float_id
    )
    reconciliations = [r for r in reconciliations if r["counted_on"] <= end]
    for rec in reconciliations:
        if rec["resolved_on"] and rec["resolved_on"] > end:
            rec.update(status="variance", resolution_note="", resolved_on=None)
    petty.update(
        reconciliations=reconciliations,
        unresolved_variances=helpers.status_count(reconciliations, "variance"),
    )
    last = reconciliations[-1]["counted_on"] if reconciliations else None
    petty.update(
        last_reconciled_on=last,
        days_since_reconciled=(day - date.fromisoformat(str(last))).days if last else None,
    )
    # No clinic target reaches a float detail, so a reconciled float
    # is not assessed here (None); never reconciled is a fact, and a
    # closed float is not stale. petty_report judges age only
    # against the clinic's own reconcile_stale_days.
    petty["reconciliation_stale"] = (
        True
        if petty["status"] == "active" and last is None
        else None
        if petty["status"] == "active"
        else False
    )


float_detail = listing.detail_maker("petty_floats", _float_flags, id_name="float_id")


def add_float(
    store: Store,
    actor: str,
    *,
    code: str,
    custodian_staff_id: int,
    limit_cents: int,
    premises_id: int | None = None,
    opened_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code, 40)
    limit_cents = validation.require_int(limit_cents, "limit_cents", minimum=1, maximum=10_000_000)
    opened = validation.require_not_future(
        validation.optional_date(opened_on, "opened_on") or date.today(), "opened_on"
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, custodian_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM petty_floats WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"petty float {code} already exists")
        float_id = helpers.insert_fields(
            conn,
            "petty_floats",
            "code premises_id custodian_staff_id limit_cents opened_on note",
            (code, premises_id, custodian_staff_id, limit_cents, opened.isoformat(), note),
        )
        helpers.audit(conn, actor, "petty.float_add", "petty_floats", float_id, code)
        return float_detail(conn, float_id)


def close_float(
    store: Store, actor: str, float_id: int, *, on: object = None, note: str = ""
) -> entries.Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        petty = helpers.get_row(conn, "petty_floats", float_id)
        if petty["status"] != "active":
            raise StateError(f"float {float_id} is already closed")
        balance = _balance(conn, float_id)
        if balance != 0:
            raise RuleError(
                f"float {petty['code']} still holds {balance} cents; bank or spend it first"
            )
        unresolved = conn.execute(
            "SELECT COUNT(*) FROM petty_reconciliations WHERE float_id = ? AND status = 'variance'",
            (float_id,),
        ).fetchone()[0]
        if unresolved:
            raise RuleError(f"float {petty['code']} has {unresolved} unresolved variance(s)")
        helpers.update_fields(
            conn,
            "petty_floats",
            float_id,
            "status closed_on note",
            ("closed", day.isoformat(), note or str(petty["note"])),
        )
        helpers.audit(
            conn, actor, "petty.float_close", "petty_floats", float_id, str(petty["code"])
        )
        return float_detail(conn, float_id)


def record_transaction(
    store: Store,
    actor: str,
    *,
    float_id: int,
    kind: str,
    amount_cents: int,
    occurred_on: object = None,
    category: str = "other",
    staff_id: int | None = None,
    description: str = "",
    receipt_ref: str = "",
    note: str = "",
    replaces: int | None = None,
    separate: bool = False,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    answer = (replaces, separate)
    kind = validation.require_choice(kind, "kind", TRANSACTION_KINDS)
    category = validation.require_choice(category, "category", CATEGORIES)
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=10_000_000
    )
    day = validation.require_not_future(
        validation.optional_date(occurred_on, "occurred_on") or date.today(), "occurred_on"
    )
    description = validation.optional_text(description, "description")
    receipt_ref = validation.optional_text(receipt_ref, "receipt_ref", max_len=120)
    note = validation.optional_text(note, "note")
    if kind == "spend" and not description:
        raise ValidationError("a petty cash spend requires a description")
    with store.write() as conn:
        petty = helpers.get_row(conn, "petty_floats", float_id)
        if petty["status"] != "active":
            raise StateError(f"float {float_id} is closed")
        link = manual_link(
            conn, float_id, day, category, description, answer, kind=kind, receipt_ref=receipt_ref
        )
        day_posted = validation.today() if link else day
        if staff_id is not None:
            helpers.active_staff(conn, staff_id)
        balance = _balance(conn, float_id)
        if kind == "spend" and amount_cents > balance:
            raise RuleError(
                f"spend of {amount_cents} exceeds float {petty['code']} balance {balance}"
            )
        if kind == "top_up" and balance + amount_cents > helpers.row_int(petty, "limit_cents"):
            raise RuleError(
                f"top-up would take float {petty['code']} to {balance + amount_cents},"
                f" above its limit {petty['limit_cents']}"
            )
        _check_timeline(
            conn,
            float_id,
            day_posted,
            -amount_cents if kind == "spend" else amount_cents,
            helpers.row_int(petty, "limit_cents") if kind == "top_up" else None,
        )
        txn_id = helpers.insert_fields(
            conn,
            "petty_transactions",
            float_id=float_id,
            kind=kind,
            category=category,
            amount_cents=amount_cents,
            occurred_on=day,
            staff_id=staff_id,
            description=description,
            receipt_ref=receipt_ref,
            note=note,
            posted_on=day_posted if link else None,
            corrects_id=link,
        )
        # Description can name a client: audit carries kind and amount only.
        helpers.audit(
            conn, actor, "petty.transaction", "petty_transactions", txn_id, f"{kind}:{amount_cents}"
        )
        return float_detail(conn, float_id)


def void_transaction(
    store: Store, actor: str, transaction_id: int, *, reason: str, voided_on: object = None
) -> entries.Record:
    actor = helpers.require_actor(actor)
    reason = validation.require_text(reason, "reason")
    day = validation.require_not_future(
        validation.optional_date(voided_on, "voided_on") or date.today(), "voided_on"
    )
    with store.write() as conn:
        txn = helpers.get_row(conn, "petty_transactions", transaction_id)
        if txn["status"] != "recorded":
            raise StateError(f"transaction {transaction_id} is already void")
        validation.require_order(
            day, txn["posted_on"] or txn["occurred_on"], "voided_on cannot be before occurred_on"
        )
        petty = helpers.get_row(conn, "petty_floats", helpers.row_int(txn, "float_id"))
        if petty["status"] != "active":
            raise StateError(f"float {txn['float_id']} is closed")
        # Voiding a top-up/refund must not drive the derived balance negative.
        if txn["kind"] != "spend" and _balance(conn, helpers.row_int(txn, "float_id")) < int(
            txn["amount_cents"]
        ):
            raise RuleError("voiding this transaction would take the float below zero")
        amount = int(txn["amount_cents"])
        _check_timeline(
            conn,
            helpers.row_int(txn, "float_id"),
            day,
            amount if txn["kind"] == "spend" else -amount,
            None,
        )
        helpers.update_fields(
            conn,
            "petty_transactions",
            transaction_id,
            "status void_reason voided_on",
            ("void", reason, day.isoformat()),
        )
        helpers.audit(
            conn, actor, "petty.transaction_void", "petty_transactions", transaction_id, ""
        )
        return float_detail(conn, helpers.row_int(txn, "float_id"))


def reconcile_float(
    store: Store,
    actor: str,
    *,
    float_id: int,
    counted_cents: int,
    counter_staff_id: int,
    counted_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    counted_cents = validation.require_int(
        counted_cents, "counted_cents", minimum=0, maximum=10_000_000
    )
    day = validation.require_not_future(
        validation.optional_date(counted_on, "counted_on") or date.today(), "counted_on"
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        petty = helpers.get_row(conn, "petty_floats", float_id)
        if petty["status"] != "active":
            raise StateError(f"float {float_id} is closed")
        helpers.active_staff(conn, counter_staff_id)
        if counter_staff_id == helpers.row_int(petty, "custodian_staff_id"):
            raise RuleError("the custodian cannot reconcile their own float")
        # The count is judged against the balance on the counted
        # day: a later movement has not happened yet on that day,
        # so it cannot create a variance in an earlier month.
        expected = _balance(conn, float_id, as_of=day)
        variance = counted_cents - expected
        status = "balanced" if variance == 0 else "variance"
        rec_id = helpers.insert_fields(
            conn,
            "petty_reconciliations",
            "float_id counted_on counted_cents expected_cents "
            "variance_cents counter_staff_id status note",
            (
                float_id,
                day.isoformat(),
                counted_cents,
                expected,
                variance,
                counter_staff_id,
                status,
                note,
            ),
        )
        helpers.audit(conn, actor, "petty.reconcile", "petty_reconciliations", rec_id, status)
        detail = float_detail(conn, float_id, as_of=day)
        detail.update(reconciliation_id=rec_id, variance_cents=variance)
        return detail


def resolve_variance(
    store: Store, actor: str, reconciliation_id: int, *, resolution_note: str, on: object = None
) -> entries.Record:
    actor = helpers.require_actor(actor)
    resolution_note = validation.require_text(resolution_note, "resolution_note")
    day = validation.require_not_future(validation.optional_date(on, "on") or date.today(), "on")
    with store.write() as conn:
        rec = helpers.get_row(conn, "petty_reconciliations", reconciliation_id)
        validation.require_order(
            day, rec["counted_on"], "petty-variance-resolve needs a day on or after the count"
        )
        if rec["status"] != "variance":
            raise StateError(f"reconciliation {reconciliation_id} has no open variance")
        helpers.update_fields(
            conn,
            "petty_reconciliations",
            reconciliation_id,
            "status resolution_note resolved_on",
            ("resolved", resolution_note, day.isoformat()),
        )
        return audited(
            conn,
            actor,
            "petty.variance_resolve",
            "petty_reconciliations",
            reconciliation_id,
            float_detail,
            "",
            as_of=day,
            detail_id=helpers.row_int(rec, "float_id"),
        )


list_floats = listing.detail_lister(
    "petty_floats|code|status:str? as_of:object",
    float_detail,
    ("choice:status;day", FLOAT_STATUSES),
)


def petty_report(
    store: Store, *, as_of: object = None, days: int = 90, reconcile_stale_days: int | None
) -> entries.Record:
    """Petty posture; stale age is the clinic's own choice.

    ``reconcile_stale_days`` is required explicitly: a number is the
    clinic's target (stale means days since reconciliation exceeds
    it), ``None`` means not assessed. The program invents no target.
    A float never reconciled is listed as a fact either way.
    """
    day = validation.optional_date(as_of, "as_of") or date.today()
    days = validation.require_int(days, "days", minimum=1, maximum=366)
    if reconcile_stale_days is not None:
        reconcile_stale_days = validation.require_int(
            reconcile_stale_days, "reconcile_stale_days", minimum=0, maximum=3650
        )
    since = (day - timedelta(days=days - 1)).isoformat()
    floats = [f for f in list_floats(store, as_of=day) if f["opened_on"] <= day.isoformat()]
    rows = []
    for petty in floats:
        spend = [t for t in petty["transactions"] if t["kind"] == "spend"]
        by_category: entries.Counts = {}
        missing = 0
        for txn in spend:
            posted = txn["posted_on"] or txn["occurred_on"]
            if txn["status"] == "void" and not txn["voided_on"]:
                continue
            # A reversal in this window offsets its original spend,
            # even if that spend was in a previous window.
            sign = int(posted >= since) - int((txn["voided_on"] or "") >= since)
            category = str(txn["category"])
            if sign:
                by_category[category] = by_category.get(category, 0) + sign * int(
                    txn["amount_cents"]
                )
            if txn["status"] == "recorded" and posted >= since and not txn["receipt_ref"]:
                missing += 1
        rows.append(
            {
                "float_id": petty["id"],
                "code": petty["code"],
                "status": petty["status"],
                "custodian_name": petty["custodian_name"],
                "balance_cents": petty["balance_cents"],
                "limit_cents": petty["limit_cents"],
                "spend_in_window_cents": sum(by_category.values()),
                "spend_by_category": by_category,
                "spends_without_receipt": missing,
                "unresolved_variances": petty["unresolved_variances"],
                "last_reconciled_on": petty["last_reconciled_on"],
                "days_since_reconciled": petty["days_since_reconciled"],
                "reconciliation_stale": (
                    True
                    if petty["status"] == "active" and petty["last_reconciled_on"] is None
                    else None
                    if petty["status"] == "active" and reconcile_stale_days is None
                    else bool(
                        petty["status"] == "active"
                        and int(petty["days_since_reconciled"] or 0)
                        > (reconcile_stale_days if reconcile_stale_days is not None else 0)
                    )
                ),
            }
        )
    active = [e for e in rows if e["status"] == "active"]
    return {
        "as_of": day.isoformat(),
        "window_days": days,
        "reconcile_stale_days": reconcile_stale_days,
        "floats": rows,
        "stale_reconciliations": [e for e in active if e["reconciliation_stale"]],
        "unresolved_variances": [e for e in rows if helpers.row_int(e, "unresolved_variances") > 0],
        "totals": {
            "floats": len(rows),
            "active": len(active),
            "balance_cents": sum(helpers.row_int(e, "balance_cents") for e in active),
            "spend_in_window_cents": sum(helpers.row_int(e, "spend_in_window_cents") for e in rows),
            "spends_without_receipt": sum(
                helpers.row_int(e, "spends_without_receipt") for e in rows
            ),
            "unresolved_variances": sum(helpers.row_int(e, "unresolved_variances") for e in rows),
            "stale_reconciliations": (
                None
                if reconcile_stale_days is None
                else sum(1 for e in active if e["reconciliation_stale"])
            ),
            "never_reconciled": sum(1 for e in active if e["last_reconciled_on"] is None),
        },
    }
