"""Donations, fundraising appeals and recurring pledges, in integer cents.

Operations only. This records voluntary giving outside grant funding:
who gave (or that a gift was anonymous), what it was restricted to,
whether it was thanked, and whether a pledge instalment is due. It
does not process payments, calculate tax relief, or decide how
restricted funds may be spent. Donor names and contact details stay
out of CSV register exports and out of the aggregate report.
"""

from datetime import date, timedelta

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .retention import add_months
from .store import Store

APPEAL_STATUSES = ("draft", "active", "closed", "cancelled")
DONOR_KINDS = ("individual", "organisation", "trust", "community_group")
DONOR_STATUSES = ("active", "do_not_contact", "archived")
DONATION_METHODS = ("cash", "bank_transfer", "card", "cheque", "direct_debit", "in_kind", "other")
RESTRICTIONS = ("unrestricted", "restricted", "endowment")
DONATION_STATUSES = ("pending", "received", "refunded", "failed")
PLEDGE_FREQUENCIES = ("weekly", "monthly", "quarterly", "annual")
PLEDGE_STATUSES = ("active", "paused", "completed", "cancelled")
_FREQUENCY_DAYS = {"weekly": 7, "monthly": 30, "quarterly": 91, "annual": 365}


def received_donations_as_of(
    conn: entries.Conn, column: str, row_id: int, day: date
) -> tuple[int, int]:
    """Received total and count for one appeal or pledge as of a day.

    A gift received after the day is not in that day's total, and a
    gift refunded after the day still counted as received then; the
    refund belongs to its own month. This is the same rule the
    donations report totals already use, so an appeal or pledge line
    can never disagree with the report it sits in.
    """
    if column not in ("appeal_id", "pledge_id"):
        raise ValidationError(f"invalid donation column: {column!r}")
    rows = conn.execute(
        f"SELECT id, status, amount_cents, refunded_on FROM donations WHERE {column} = ? "
        "AND received_on <= ?",
        (row_id, day.isoformat()),
    ).fetchall()
    amounts = [int(row["amount_cents"]) for row in rows if received_by(conn, row, day)]
    return sum(amounts), len(amounts)


def received_by(conn: entries.Conn, row: entries.Row, day: date) -> bool:
    donation = helpers.row_dict(row)
    history.restore(conn, "donations", donation, day)
    return donation["status"] == "received" or bool(
        donation["status"] == "refunded"
        and donation["refunded_on"]
        and donation["refunded_on"] > day.isoformat()
    )


def appeal_detail(
    conn: entries.Conn, appeal_id: int, *, as_of: date | None = None
) -> entries.Record:
    appeal = helpers.fetch_dict(conn, "fundraising_appeals", appeal_id)
    day = as_of or date.today()
    history.restore(conn, "fundraising_appeals", appeal, day)
    received, donation_count = received_donations_as_of(conn, "appeal_id", appeal_id, day)
    appeal.update(received_cents=received, donation_count=donation_count)
    target = int(appeal["target_cents"])
    appeal.update(
        pct_of_target=round(100.0 * received / target, 1) if target else None,
        target_met=bool(target and received >= target),
        days_remaining=(date.fromisoformat(helpers.row_text(appeal, "ends_on")) - day).days,
        overdue_open=bool(
            appeal["status"] == "active"
            and date.fromisoformat(helpers.row_text(appeal, "ends_on")) < day
        ),
    )
    return appeal


def add_appeal(
    store: Store,
    actor: str,
    *,
    code: str,
    title: str,
    starts_on: object,
    ends_on: object,
    target_cents: int = 0,
    restricted: bool = False,
    owner_staff_id: int | None = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code, 40)
    title = validation.require_text(title, "title")
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    if ends <= starts:
        raise ValidationError("ends_on must be after starts_on")
    target_cents = validation.require_int(
        target_cents, "target_cents", minimum=0, maximum=1_000_000_000
    )
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        if owner_staff_id is not None:
            helpers.active_staff(conn, owner_staff_id)
        if conn.execute("SELECT id FROM fundraising_appeals WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"appeal code {code} already exists")
        appeal_id = helpers.insert_audited(
            conn,
            actor,
            "fundraising_appeals",
            "donations.appeal.add",
            "code title target_cents starts_on ends_on restricted owner_staff_id note",
            (
                code,
                title,
                target_cents,
                starts.isoformat(),
                ends.isoformat(),
                1 if restricted else 0,
                owner_staff_id,
                note,
            ),
            audit_detail=code,
        )
        return appeal_detail(conn, appeal_id)


def transition_appeal(
    store: Store, actor: str, appeal_id: int, *, to_status: str, on: object = None, note: str = ""
) -> entries.Record:
    actor, to_status, day, note = helpers.transition_inputs(
        actor, to_status, ("active", "closed", "cancelled"), on, note, "to_status/on/note"
    )
    if to_status == "cancelled" and not note:
        raise ValidationError("cancelling an appeal needs a note")
    allowed = {"active": ("draft",), "closed": ("active",), "cancelled": ("draft", "active")}
    with store.write() as conn:
        appeal = helpers.get_row(conn, "fundraising_appeals", appeal_id)
        if appeal["status"] not in allowed[to_status]:
            raise StateError(
                f"appeal {appeal_id} is {appeal['status']}; cannot move to {to_status}"
            )
        if to_status == "closed":
            pending = helpers.row_count(
                conn, "donations WHERE appeal_id = ? AND status = 'pending'", (appeal_id,)
            )
            if pending:
                raise RuleError(f"{pending} pending donation(s) block closing this appeal")
            open_pledges = helpers.row_count(
                conn, "donation_pledges WHERE appeal_id = ? AND status = 'active'", (appeal_id,)
            )
            if open_pledges and not note:
                raise RuleError(
                    f"{open_pledges} active pledge(s) still point at this appeal;"
                    " add a note to close anyway"
                )
        history.remember(conn, "fundraising_appeals", appeal, day)
        conn.execute(
            "UPDATE fundraising_appeals SET status = ?,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (to_status, note, note, helpers.now_iso(), appeal_id),
        )
        helpers.audit(
            conn, actor, f"donations.appeal.{to_status}", "fundraising_appeals", appeal_id, ""
        )
        return appeal_detail(conn, appeal_id, as_of=day)


list_appeals = listing.detail_lister(
    "fundraising_appeals|ends_on, id|status:str? as_of:object",
    appeal_detail,
    ("day;choice:status", APPEAL_STATUSES),
)


def donor_detail(conn: entries.Conn, donor_id: int) -> entries.Record:
    donor = helpers.fetch_dict(conn, "donors", donor_id)
    donor.update(
        received_cents=helpers.sum_rows(
            conn,
            "amount_cents",
            "donations WHERE donor_id = ? AND status = 'received'",
            (donor_id,),
        ),
        donation_count=helpers.row_count(
            conn, "donations WHERE donor_id = ? AND status = 'received'", (donor_id,)
        ),
        active_pledges=helpers.row_count(
            conn, "donation_pledges WHERE donor_id = ? AND status = 'active'", (donor_id,)
        ),
    )
    return donor


def add_donor(
    store: Store,
    actor: str,
    *,
    name: str,
    kind: str = "individual",
    contact: str = "",
    consent_to_contact: bool = False,
    anonymous: bool = False,
    note: str = "",
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    kind = validation.require_choice(kind, "kind", DONOR_KINDS)
    contact = validation.optional_text(contact, "contact", max_len=200)
    note = validation.optional_text(note, "note")
    if consent_to_contact and not contact:
        raise ValidationError("consent_to_contact needs a contact to reach the donor on")
    if anonymous and consent_to_contact:
        raise ValidationError("an anonymous donor cannot also consent to contact")
    with store.write() as conn:
        key = validation.normalize_name(name)
        for row in conn.execute("SELECT id, name FROM donors WHERE status != 'archived'"):
            if validation.normalize_name(helpers.row_text(row, "name")) == key:
                raise RuleError(f"donor {int(row['id'])} already matches that name")
        donor_id = helpers.insert_audited(
            conn,
            actor,
            "donors",
            "donations.donor.add",
            "name kind contact consent_to_contact anonymous note",
            (name, kind, contact, 1 if consent_to_contact else 0, 1 if anonymous else 0, note),
            audit_detail=kind,
        )
        return donor_detail(conn, donor_id)


def transition_donor(
    store: Store, actor: str, donor_id: int, *, to_status: str, note: str = ""
) -> entries.Record:
    actor, to_status = helpers.actor_choice(actor, to_status, "to_status", DONOR_STATUSES)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        donor = helpers.get_row(conn, "donors", donor_id)
        if donor["status"] == to_status:
            raise StateError(f"donor {donor_id} is already {to_status}")
        if to_status == "archived":
            active = helpers.row_count(
                conn, "donation_pledges WHERE donor_id = ? AND status = 'active'", (donor_id,)
            )
            if active:
                raise RuleError(f"{active} active pledge(s) block archiving this donor")
        # Do-not-contact also withdraws consent and drops the contact.
        conn.execute(
            "UPDATE donors SET status = ?,"
            " consent_to_contact = CASE WHEN ? = 'do_not_contact' THEN 0"
            " ELSE consent_to_contact END,"
            " contact = CASE WHEN ? = 'do_not_contact' THEN '' ELSE contact END,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (to_status, to_status, to_status, note, note, helpers.now_iso(), donor_id),
        )
        helpers.audit(conn, actor, f"donations.donor.{to_status}", "donors", donor_id, "")
        return donor_detail(conn, donor_id)


list_donors = listing.detail_lister(
    "donors|id|status:str? kind:str?",
    donor_detail,
    ("choice:status;choice:kind", DONOR_STATUSES, DONOR_KINDS),
)


def donation_detail(
    conn: entries.Conn,
    donation_id: int,
    *,
    as_of: date | None = None,
    thank_target_days: int | None = None,
) -> entries.Record:
    """One donation with its thanking posture.

    How quickly a donor should be thanked is the clinic's own
    policy choice with no external source, so ``thank_target_days``
    is stated by the clinic and never invented here. Without one,
    an unthanked gift is not assessed (``thank_overdue`` is None);
    a thanked, anonymous or unreceived gift is never overdue.
    """
    if thank_target_days is not None:
        thank_target_days = validation.require_int(
            thank_target_days, "thank_target_days", minimum=0, maximum=3650
        )
    donation = helpers.fetch_dict(conn, "donations", donation_id)
    day = as_of or date.today()
    received = date.fromisoformat(helpers.row_text(donation, "received_on"))
    history.restore(conn, "donations", donation, day)
    if donation["refunded_on"] and donation["refunded_on"] > day.isoformat():
        donation.update(status="received", refunded_on=None)
    if donation["status"] in ("pending", "received"):
        donation["refund_reason"] = ""
    if donation["thanked_on"] and donation["thanked_on"] > day.isoformat():
        donation["thanked_on"] = None
    donation["age_days"] = (day - received).days
    awaiting_thanks = (
        donation["status"] == "received"
        and donation["donor_id"] is not None
        and donation["thanked_on"] is None
    )
    donation["thank_overdue"] = (
        None
        if awaiting_thanks and thank_target_days is None
        else bool(awaiting_thanks and donation["age_days"] > thank_target_days)
    )
    return donation


def _pay_instalment(conn: entries.Conn, pledge: entries.Row, received: date) -> None:
    paid = int(pledge["instalments_paid"]) + 1
    total = pledge["instalments_total"]
    done = total is not None and paid >= int(total)
    history.remember(conn, "donation_pledges", pledge, received)
    if pledge["frequency"] == "monthly":
        next_due = add_months(helpers.row_date(pledge, "starts_on"), paid)
    else:
        next_due = received + timedelta(days=_FREQUENCY_DAYS[helpers.row_text(pledge, "frequency")])
    conn.execute(
        "UPDATE donation_pledges SET instalments_paid = ?, next_due_on = ?,"
        " status = CASE WHEN ? THEN 'completed' ELSE status END, updated_at = ?"
        " WHERE id = ?",
        (paid, next_due.isoformat(), 1 if done else 0, helpers.now_iso(), pledge["id"]),
    )


def record_donation(
    store: Store,
    actor: str,
    *,
    amount_cents: int,
    received_on: object = None,
    donor_id: int | None = None,
    appeal_id: int | None = None,
    pledge_id: int | None = None,
    reference: str = "",
    method: str = "bank_transfer",
    restriction: entries.OptText = None,
    gift_aid_declared: bool = False,
    status: str = "received",
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=1_000_000_000
    )
    received = validation.require_not_future(
        validation.parse_date(received_on, "received_on")
        if received_on is not None
        else date.today(),
        "received_on",
    )
    reference = validation.optional_text(reference, "reference", max_len=80).upper()
    method = validation.require_choice(method, "method", DONATION_METHODS)
    status = validation.require_choice(status, "status", ("pending", "received"))
    note = validation.optional_text(note, "note")
    if gift_aid_declared and donor_id is None:
        raise ValidationError("a gift-aid declaration needs an identified donor")
    with store.write() as conn:
        if donor_id is not None:
            donor = helpers.get_row(conn, "donors", donor_id)
            if donor["status"] == "archived":
                raise StateError(f"donor {donor_id} is archived; cannot record a donation")
            if gift_aid_declared and donor["anonymous"]:
                raise RuleError("an anonymous donor cannot make a gift-aid declaration")
        appeal_restricted = False
        if appeal_id is not None:
            appeal = helpers.get_row(conn, "fundraising_appeals", appeal_id)
            if appeal["status"] != "active":
                raise StateError(
                    f"appeal {appeal_id} is {appeal['status']}; donations need an active appeal"
                )
            appeal_restricted = bool(appeal["restricted"])
        pledge = None
        if pledge_id is not None:
            pledge = helpers.get_row(conn, "donation_pledges", pledge_id)
            if pledge["status"] != "active":
                raise StateError(f"pledge {pledge_id} is {pledge['status']}; cannot pay into it")
            if donor_id is not None and int(pledge["donor_id"]) != donor_id:
                raise RuleError("donation donor does not match the pledge donor")
            donor_id = int(pledge["donor_id"])
            if appeal_id is None and pledge["appeal_id"] is not None:
                appeal_id = int(pledge["appeal_id"])
        if restriction is None:
            restriction = "restricted" if appeal_restricted else "unrestricted"
        restriction = validation.require_choice(restriction, "restriction", RESTRICTIONS)
        if appeal_restricted and restriction == "unrestricted":
            raise RuleError("donations to a restricted appeal cannot be unrestricted")
        if reference and any(
            validation.identity_key(row["reference"]) == validation.identity_key(reference)
            for row in conn.execute(
                "SELECT reference FROM donations WHERE reference != ''"
            ).fetchall()
        ):
            raise RuleError(f"donation reference {reference} already exists")
        donation_id = helpers.insert_fields(
            conn,
            "donations",
            donor_id=donor_id,
            appeal_id=appeal_id,
            pledge_id=pledge_id,
            reference=reference,
            amount_cents=amount_cents,
            received_on=received.isoformat(),
            method=method,
            restriction=restriction,
            gift_aid_declared=1 if gift_aid_declared else 0,
            status=status,
            note=note,
        )
        if pledge is not None and status == "received":
            _pay_instalment(conn, pledge, received)
        helpers.audit(
            conn, actor, "donations.donation.record", "donations", donation_id, restriction
        )
        return donation_detail(conn, donation_id, as_of=received)


def transition_donation(
    store: Store,
    actor: str,
    donation_id: int,
    *,
    to_status: str,
    on: object = None,
    reason: str = "",
) -> entries.Record:
    actor, to_status, day, reason = helpers.transition_inputs(
        actor, to_status, ("received", "refunded", "failed"), on, reason, "to_status/on/reason"
    )
    if to_status in ("refunded", "failed") and not reason:
        raise ValidationError(f"marking a donation {to_status} needs a reason")
    allowed = {"received": ("pending",), "refunded": ("received",), "failed": ("pending",)}
    with store.write() as conn:
        donation = helpers.get_row(conn, "donations", donation_id)
        if donation["status"] not in allowed[to_status]:
            raise StateError(
                f"donation {donation_id} is {donation['status']}; cannot move to {to_status}"
            )
        validation.require_not_future(day, "on")
        if day < date.fromisoformat(helpers.row_text(donation, "received_on")):
            raise ValidationError("transition date cannot precede the received date")
        history.remember(conn, "donations", donation, day)
        helpers.update_audited(
            conn,
            actor,
            "donations",
            donation_id,
            f"donations.donation.{to_status}",
            "status refund_reason refunded_on",
            (to_status, reason, day.isoformat() if to_status == "refunded" else None),
        )
        if to_status == "received" and donation["pledge_id"] is not None:
            pledge = helpers.get_row(conn, "donation_pledges", donation["pledge_id"])
            _pay_instalment(conn, pledge, day)
        if to_status == "refunded":
            from .gift_aid_history import on_refund

            return {
                **on_refund(conn, donation_id, day),
                **donation_detail(conn, donation_id, as_of=day),
            }
        return donation_detail(conn, donation_id, as_of=day)


from .donations_pledges import (  # noqa: E402
    add_pledge as add_pledge,
    donations_report as donations_report,
    list_donations as list_donations,
    list_pledges as list_pledges,
    merge_donors as merge_donors,
    pledge_detail as pledge_detail,
    thank_donation as thank_donation,
    transition_pledge as transition_pledge,
)
