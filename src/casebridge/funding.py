"""Programmes, funding grants, budgets and expenses.

Money is integer cents throughout; floats never touch a ledger.
A grant moves applied -> awarded -> active -> closed (or rejected).
Budget lines allocate the grant across categories and may not
over-allocate it; expenses draw against a category line when one
exists and against the grant total always. Voiding keeps the row
for audit instead of deleting history. Reports show remaining
funds, burn rate and a projected exhaustion date so a programme
lead sees trouble before the money runs out. This is bookkeeping
support, not accounting advice.
"""

import re
from datetime import date, timedelta

from . import helpers, history, listing, validation
from .corrections import correct_expense as correct_expense, manual_link
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .grant_budgets import _spent_cents, budget_category, check_expense_budget
from .store import Store

GRANT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "applied": ("awarded", "rejected"),
    "awarded": ("active", "closed"),
    "active": ("closed",),
    "closed": (),
    "rejected": (),
}
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
ISO_4217 = frozenset(
    (
        "AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF "
        "BMD BND BOB BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP CNY COP CRC "
        "CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS "
        "GIP GMD GNF GTQ GYD HKD HNL HRK HTG HUF IDR ILS INR IQD IRR ISK "
        "JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD "
        "LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN "
        "NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON "
        "RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLL SOS SRD SSP STN SYP "
        "SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES "
        "VND VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWG ZWL "
    ).split()
)


# --- grants -----------------------------------------------------------


def _grant_flags(conn: Conn, grant: Record, day: date, grant_id: int) -> None:
    history.restore(conn, "grants", grant, day)
    programme = helpers.get_row(conn, "programmes", int(grant["programme_id"]))
    grant["programme_name"] = programme["name"]
    budgets = helpers.select_rows(
        conn, "grant_budgets WHERE grant_id = ? ORDER BY category", (grant_id,)
    )
    for line in budgets:
        line["spent_cents"] = _spent_cents(conn, grant_id, line["category"], as_of=day.isoformat())
        line["remaining_cents"] = int(line["allocated_cents"]) - line["spent_cents"]
        line["spent_percent"] = (
            round(100 * line["spent_cents"] / int(line["allocated_cents"]), 1)
            if line["allocated_cents"]
            else None
        )
    grant["budget_lines"] = budgets
    grant["allocated_cents"] = sum(int(b["allocated_cents"]) for b in budgets)
    grant["unallocated_cents"] = int(grant["amount_cents"]) - grant["allocated_cents"]
    grant["spent_cents"] = _spent_cents(conn, grant_id, as_of=day.isoformat())
    grant["remaining_cents"] = int(grant["amount_cents"]) - grant["spent_cents"]
    grant["spent_percent"] = (
        round(100 * grant["spent_cents"] / int(grant["amount_cents"]), 1)
        if grant["amount_cents"]
        else None
    )
    grant["expense_count"] = helpers.row_count(
        conn,
        "grant_expenses WHERE grant_id = ? AND COALESCE(posted_on, spent_on) <= ?"
        " AND (voided = 0 OR (voided_on IS NOT NULL AND voided_on > ?))",
        (grant_id, day.isoformat(), day.isoformat()),
    )
    # Burn rate over the elapsed grant period and projected exhaustion.
    grant["days_remaining"] = None
    grant["burn_cents_per_day"] = None
    grant["projected_exhaustion_on"] = None
    if grant["starts_on"] and grant["ends_on"]:
        starts = date.fromisoformat(grant["starts_on"])
        ends = date.fromisoformat(grant["ends_on"])
        grant["days_remaining"] = (ends - day).days
        elapsed = max(1, (min(day, ends) - starts).days)
        if grant["spent_cents"] > 0 and day >= starts:
            burn = grant["spent_cents"] / elapsed
            grant["burn_cents_per_day"] = round(burn, 2)
            if burn > 0 and grant["remaining_cents"] > 0:
                grant["projected_exhaustion_on"] = (
                    day + timedelta(days=int(grant["remaining_cents"] / burn))
                ).isoformat()
        total_days = max(1, (ends - starts).days)
        grant["period_elapsed_percent"] = round(
            100 * min(max((day - starts).days, 0), total_days) / total_days, 1
        )
    payments = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS scheduled,"
        " COALESCE(SUM(CASE WHEN received_on IS NOT NULL"
        " AND received_on <= ? THEN amount_cents END), 0)"
        " AS received,"
        " SUM(CASE WHEN (received_on IS NULL OR received_on > ?) AND due_on < ?"
        " THEN 1 ELSE 0 END) AS overdue"
        " FROM grant_payments WHERE grant_id = ?",
        (day.isoformat(), day.isoformat(), day.isoformat(), grant_id),
    ).fetchone()
    grant["payments_scheduled_cents"] = int(payments["scheduled"])
    grant["payments_received_cents"] = int(payments["received"])
    grant["payments_outstanding_cents"] = (
        grant["payments_scheduled_cents"] - grant["payments_received_cents"]
    )
    grant["payments_overdue"] = int(payments["overdue"] or 0)
    grant["cash_position_cents"] = grant["payments_received_cents"] - grant["spent_cents"]
    grant["reporting_overdue"] = bool(
        grant["status"] in ("awarded", "active")
        and grant["reporting_due_on"]
        and date.fromisoformat(grant["reporting_due_on"]) < day
    )


grant_detail = listing.detail_maker("grants", _grant_flags, id_name="grant_id")


def add_grant(
    store: Store,
    actor: str,
    *,
    programme_id: int,
    funder: str,
    amount_cents: int,
    currency: str = "",
    reference: str = "",
    applied_on: object = None,
    starts_on: object = None,
    ends_on: object = None,
    reporting_due_on: object = None,
    note: str = "",
) -> Record:
    actor, funder = helpers.actor_text(actor, funder, "funder")
    amount_cents = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10**12)
    currency = validation.require_text(currency, "currency", max_len=3).upper()
    if not CURRENCY_RE.match(currency) or currency not in ISO_4217:
        raise ValidationError(
            "currency is required: choose an ISO 4217 three-letter code "
            "like EGP or GBP; no currency is assumed"
        )
    reference, note = helpers.optional_pair(reference, "reference", note, "note", first_max=200)
    applied = validation.optional_date(applied_on, "applied_on")
    if applied is not None:
        validation.require_not_future(applied, "applied_on")
    starts = validation.optional_date(starts_on, "starts_on")
    ends = validation.optional_date(ends_on, "ends_on")
    reporting = validation.optional_date(reporting_due_on, "reporting_due_on")
    helpers.require_order(ends, starts, "ends_on cannot be before starts_on")
    helpers.require_order(starts, applied, "starts_on cannot be before applied_on")
    helpers.require_order(reporting, applied, "reporting_due_on cannot be before applied_on")
    helpers.require_order(reporting, starts, "reporting_due_on cannot be before starts_on")
    with store.write() as conn:
        programme = helpers.get_row(conn, "programmes", programme_id)
        if not programme["active"]:
            raise RuleError(f"programme {programme_id} is inactive")
        if reference:
            # Python identity keys, not SQLite lower(): lower() folds
            # ASCII only, so one grant could be recorded twice when the
            # funder or reference is copied with a non-ASCII case change.
            duplicate = next(
                (
                    row
                    for row in conn.execute(
                        "SELECT id, funder, reference FROM grants WHERE reference != ''"
                    ).fetchall()
                    if validation.identity_key(row["funder"]) == validation.identity_key(funder)
                    and validation.identity_key(row["reference"])
                    == validation.identity_key(reference)
                ),
                None,
            )
            if duplicate:
                raise RuleError(
                    f"grant reference '{reference}' from {funder} already recorded"
                    f" (id {duplicate['id']})"
                )
        grant_id = helpers.insert_audited(
            conn,
            actor,
            "grants",
            "grant.add",
            programme_id=programme_id,
            funder=funder,
            reference=reference,
            amount_cents=amount_cents,
            currency=currency,
            applied_on=applied.isoformat() if applied else None,
            starts_on=starts.isoformat() if starts else None,
            ends_on=ends.isoformat() if ends else None,
            reporting_due_on=reporting.isoformat() if reporting else None,
            note=note,
            audit_detail=funder,
        )
        return grant_detail(conn, grant_id)


def update_grant(
    store: Store,
    actor: str,
    grant_id: int,
    *,
    funder: str | None = None,
    amount_cents: int | None = None,
    currency: str | None = None,
) -> Record:
    """Correct grant funder/amount/currency with before/after audit."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        if grant["status"] == "closed":
            raise StateError("grant is closed; corrections need a new grant")
        new_funder = validation.require_text(funder, "funder") if funder else grant["funder"]
        new_amount = (
            validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10**12)
            if amount_cents is not None
            else int(grant["amount_cents"])
        )
        new_currency = grant["currency"]
        if currency:
            new_currency = currency.upper()
            if new_currency not in ISO_4217:
                raise ValidationError("currency must be an ISO 4217 code like EGP or GBP")
        spent = _spent_cents(conn, grant_id)
        allocated = helpers.sum_rows(
            conn, "allocated_cents", "grant_budgets WHERE grant_id = ?", (grant_id,)
        )
        scheduled = helpers.sum_rows(
            conn, "amount_cents", "grant_payments WHERE grant_id = ?", (grant_id,)
        )
        recorded = helpers.sum_rows(
            conn, "amount_cents", "grant_expenses WHERE grant_id = ?", (grant_id,)
        )
        # Money already recorded under this grant is in its saved
        # currency's minor units. Changing the currency now would
        # reinterpret every budget line, expense and instalment at
        # another currency's exponent, so only a grant with no money
        # recorded yet may correct a currency typo.
        if new_currency != grant["currency"] and (allocated or scheduled or recorded):
            raise RuleError(
                f"grant currency is {grant['currency']} and money is already"
                f" recorded in it; changing it to {new_currency} would"
                " reinterpret every recorded amount"
            )
        floor = max(spent, allocated, scheduled)
        if new_amount < floor:
            raise RuleError(
                f"amount {new_amount} is below money already committed {floor}"
                f" (spent {spent}, allocated {allocated}, scheduled {scheduled})"
            )
        helpers.update_fields(
            conn,
            "grants",
            grant_id,
            funder=new_funder,
            amount_cents=new_amount,
            currency=new_currency,
        )
        helpers.audit(
            conn,
            actor,
            "grant.update",
            "grants",
            grant_id,
            f"funder: {grant['funder']} -> {new_funder}; "
            f"amount_cents: {grant['amount_cents']} -> {new_amount}; "
            f"currency: {grant['currency']} -> {new_currency}",
        )
        return grant_detail(conn, grant_id)


list_grants = listing.detail_lister(
    "grants|ends_on, id|programme_id:int? status:str? as_of:object",
    grant_detail,
    ("day;parent:programme_id:programmes;choice:status", validation.GRANT_STATUSES),
)


def get_grant(store: Store, grant_id: int, *, as_of: object = None) -> Record:
    day = validation.optional_date(as_of, "as_of") or date.today()
    return grant_detail(store.conn, grant_id, as_of=day)


def transition_grant(
    store: Store,
    actor: str,
    grant_id: int,
    *,
    to_status: str,
    starts_on: object = None,
    ends_on: object = None,
    reporting_due_on: object = None,
) -> Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", validation.GRANT_STATUSES
    )
    with store.write() as conn:
        grant = helpers.get_row(conn, "grants", grant_id)
        current = grant["status"]
        helpers.check_transition(current, GRANT_TRANSITIONS, to_status, f"grant {grant_id}")
        starts = (
            validation.parse_date(starts_on, "starts_on").isoformat()
            if starts_on is not None
            else grant["starts_on"]
        )
        ends = (
            validation.parse_date(ends_on, "ends_on").isoformat()
            if ends_on is not None
            else grant["ends_on"]
        )
        reporting = (
            validation.parse_date(reporting_due_on, "reporting_due_on").isoformat()
            if reporting_due_on is not None
            else grant["reporting_due_on"]
        )
        helpers.require_order(ends, starts, "ends_on cannot be before starts_on")
        if to_status == "active" and not (starts and ends):
            raise RuleError("an active grant needs starts_on and ends_on")
        # A grant entered already awarded or active may start in a past
        # period. Later changes, including closure, belong to the desk day.
        if (
            to_status in ("closed", "rejected")
            or grant["created_at"][:10] < validation.today().isoformat()
        ):
            history.remember(conn, "grants", grant)
        helpers.update_audited(
            conn,
            actor,
            "grants",
            grant_id,
            "grant.transition",
            status=to_status,
            starts_on=starts,
            ends_on=ends,
            reporting_due_on=reporting,
            audit_detail=f"{current}->{to_status}",
        )
        return grant_detail(conn, grant_id)


# --- budgets and expenses ---------------------------------------------


def add_expense(
    store: Store,
    actor: str,
    grant_id: int,
    *,
    category: str,
    amount_cents: int,
    spent_on: object,
    description: str,
    approved_by: int | None = None,
    replaces: int | None = None,
    separate: bool = False,
) -> Record:
    actor = helpers.require_actor(actor)
    category = budget_category(category)
    amount_cents = validation.require_int(amount_cents, "amount_cents", minimum=1, maximum=10**12)
    spent = validation.parse_date(spent_on, "spent_on")
    description = validation.require_text(description, "description", max_len=500)
    with store.write() as conn:
        link = manual_link(conn, grant_id, spent, category, description, (replaces, separate))
        return _post_expense(
            conn, actor, grant_id, category, amount_cents, spent, description, approved_by, link
        )


def _post_expense(
    conn: Conn,
    actor: str,
    grant_id: int,
    category: str,
    amount_cents: int,
    spent: date,
    description: str,
    approved_by: int | None,
    link: int | None,
) -> Record:
    grant = helpers.get_row(conn, "grants", grant_id)
    if grant["status"] not in ("awarded", "active"):
        raise StateError(f"grant {grant_id} is {grant['status']}; expenses need an awarded grant")
    helpers.require_order(
        spent, grant["starts_on"], "spent_on cannot be before the grant starts_on"
    )
    helpers.require_order(grant["ends_on"], spent, "spent_on cannot be after the grant ends_on")
    if approved_by is not None:
        approver = helpers.get_row(conn, "staff", approved_by)
        if not approver["active"]:
            raise RuleError(f"approver {approved_by} is inactive")
    if spent > validation.today():
        raise ValidationError("spent_on is in the future; record the expense when it happens")
    check_expense_budget(conn, helpers.row_dict(grant), category, amount_cents)
    expense_id = helpers.insert_created(
        conn,
        "grant_expenses",
        grant_id=grant_id,
        category=category,
        amount_cents=amount_cents,
        spent_on=spent,
        corrects_id=link,
        posted_on=validation.today() if link else None,
        description=description,
        approved_by=approved_by,
    )
    if link:
        helpers.audit(conn, actor, "grant.expense_correct", "grant_expenses", expense_id, str(link))
    helpers.audit(conn, actor, "grant.expense", "grants", grant_id, category)
    return helpers.fetch_dict(conn, "grant_expenses", expense_id)


def void_expense(
    store: Store, actor: str, expense_id: int, *, reason: str, voided_on: object = None
) -> Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 1000)
    voided = (
        validation.require_not_future(validation.parse_date(voided_on, "voided_on"), "voided_on")
        if voided_on is not None
        else date.today()
    )
    with store.write() as conn:
        expense = helpers.get_row(conn, "grant_expenses", expense_id)
        if expense["voided"]:
            raise StateError(f"expense {expense_id} is already voided")
        grant = helpers.get_row(conn, "grants", int(expense["grant_id"]))
        if grant["status"] == "closed":
            raise StateError("grant is closed; expenses can no longer be voided")
        helpers.require_order(
            voided,
            expense["posted_on"] or expense["spent_on"],
            "voided_on cannot be before spent_on",
        )
        conn.execute(
            "UPDATE grant_expenses SET voided = 1, void_reason = ?, voided_on = ? WHERE id = ?",
            (reason, voided.isoformat(), expense_id),
        )
        helpers.audit(conn, actor, "grant.expense_void", "grants", int(expense["grant_id"]), reason)
        return helpers.fetch_dict(conn, "grant_expenses", expense_id)


list_expenses = listing.row_lister(
    "grant_expenses|spent_on, id|+grant_id:int! include_voided:bool=False",
    "*",
    "parent_only:grants:grant_id;unless:include_voided:voided = 0;eq:grant_id",
)


def funding_report(
    store: Store,
    *,
    as_of: object = None,
    overspend_margin_percent: float | None,
    ending_within_days: int,
) -> Record:
    """Delegate to funding_report module (API compatibility).

    Both thresholds are the clinic's choice, required explicitly;
    ``overspend_margin_percent=None`` means not assessed.
    """
    from .funding_report import funding_report as _report

    return _report(
        store,
        as_of=as_of,
        overspend_margin_percent=overspend_margin_percent,
        ending_within_days=ending_within_days,
    )


from .grant_budgets import (  # noqa: E402, I001
    set_budget_line as set_budget_line,
    vire_budget as vire_budget,
)
from .grant_payments import (  # noqa: E402, I001
    list_payments as list_payments,
    receive_payment as receive_payment,
    schedule_payment as schedule_payment,
)
from .programmes import (  # noqa: E402, I001
    add_programme as add_programme,
    deactivate_programme as deactivate_programme,
    get_programme as get_programme,
    list_programmes as list_programmes,
    programme_detail as programme_detail,
    update_programme as update_programme,
)
