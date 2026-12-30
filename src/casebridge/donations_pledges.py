"""Donation thanking, pledges, donor merging and the donations report."""

from datetime import date

from . import entries, helpers, listing, validation
from .donations import donation_detail, donor_detail, list_appeals, received_donations_as_of
from .errors import RuleError, StateError, ValidationError
from .store import Store

DONATION_STATUSES = ("pending", "received", "refunded", "failed")
PLEDGE_FREQUENCIES = ("weekly", "monthly", "quarterly", "annual")
PLEDGE_STATUSES = ("active", "paused", "completed", "cancelled")
_FREQUENCY_DAYS = {"weekly": 7, "monthly": 30, "quarterly": 91, "annual": 365}


def thank_donation(
    store: Store, actor: str, donation_id: int, *, on: object = None
) -> entries.Record:
    actor, day = helpers.actor_day(actor, on, "on")
    validation.require_not_future(day, "on")
    with store.write() as conn:
        donation = helpers.get_row(conn, "donations", donation_id)
        if donation["status"] != "received":
            raise StateError(f"donation {donation_id} is {donation['status']}; cannot thank it")
        if donation["donor_id"] is None:
            raise RuleError("an anonymous donation has nobody to thank")
        if donation["thanked_on"] is not None:
            raise StateError(f"donation {donation_id} was already thanked")
        if day < date.fromisoformat(str(donation["received_on"])):
            raise ValidationError("thank date cannot precede the received date")
        helpers.update_audited(
            conn,
            actor,
            "donations",
            donation_id,
            "donations.donation.thank",
            thanked_on=day.isoformat(),
        )
        return donation_detail(conn, donation_id, as_of=day)


def list_donations(
    store: Store,
    *,
    status: str | None = None,
    appeal_id: int | None = None,
    donor_id: int | None = None,
    as_of: object = None,
    thank_target_days: int | None = None,
) -> list[entries.Record]:
    """Donations with thanking posture against the clinic's target.

    ``thank_target_days`` is the clinic's own choice; omitted, an
    unthanked gift is not assessed instead of judged against an
    invented number.
    """
    rows = listing.detail_list(
        store,
        "donations|received_on, id",
        donation_detail,
        (
            ("day", as_of),
            ("choice", "status", status, DONATION_STATUSES),
            ("eq", "appeal_id", appeal_id),
            ("eq", "donor_id", donor_id),
        ),
        detail_kwargs={"thank_target_days": thank_target_days},
    )
    if as_of is not None:
        # As of a day, a donation received after it does not exist
        # yet: December money is never in November's list or report.
        day = validation.parse_date(as_of, "as_of")
        rows = [r for r in rows if str(r["received_on"]) <= day.isoformat()]
    return rows


def pledge_detail(
    conn: entries.Conn, pledge_id: int, *, as_of: date | None = None
) -> entries.Record:
    pledge = helpers.row_dict(helpers.get_row(conn, "donation_pledges", pledge_id))
    day = as_of or date.today()
    pledge["paid_cents"] = received_donations_as_of(conn, "pledge_id", pledge_id, day)[0]
    pledge["overdue"] = bool(
        pledge["status"] == "active" and date.fromisoformat(str(pledge["next_due_on"])) < day
    )
    pledge["days_overdue"] = (
        entries.days_since(pledge, "next_due_on", day) if pledge["overdue"] else 0
    )
    return pledge


def add_pledge(
    store: Store,
    actor: str,
    *,
    donor_id: int,
    amount_cents: int,
    frequency: str = "monthly",
    starts_on: object = None,
    appeal_id: int | None = None,
    instalments_total: int | None = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    amount_cents = validation.require_int(
        amount_cents, "amount_cents", minimum=1, maximum=1_000_000_000
    )
    frequency = validation.require_choice(frequency, "frequency", PLEDGE_FREQUENCIES)
    starts = (
        validation.parse_date(starts_on, "starts_on") if starts_on is not None else date.today()
    )
    if instalments_total is not None:
        instalments_total = validation.require_int(instalments_total, "instalments_total", 1, 600)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        donor = helpers.get_row(conn, "donors", donor_id)
        if donor["status"] == "archived":
            raise StateError(f"donor {donor_id} is archived; cannot pledge")
        if appeal_id is not None:
            appeal = helpers.get_row(conn, "fundraising_appeals", appeal_id)
            if appeal["status"] not in ("draft", "active"):
                raise StateError(f"appeal {appeal_id} is {appeal['status']}; cannot pledge to it")
        pledge_id = helpers.insert_audited(
            conn,
            actor,
            "donation_pledges",
            "donations.pledge.add",
            donor_id=donor_id,
            appeal_id=appeal_id,
            amount_cents=amount_cents,
            frequency=frequency,
            starts_on=starts.isoformat(),
            next_due_on=starts.isoformat(),
            instalments_total=instalments_total,
            note=note,
            audit_detail=frequency,
        )
        return pledge_detail(conn, pledge_id, as_of=starts)


def transition_pledge(
    store: Store, actor: str, pledge_id: int, *, to_status: str, note: str = ""
) -> entries.Record:
    actor, to_status = helpers.actor_choice(
        actor, to_status, "to_status", ("active", "paused", "cancelled")
    )
    note = validation.optional_text(note, "note")
    if to_status == "cancelled" and not note:
        raise ValidationError("cancelling a pledge needs a note")
    allowed = helpers.transitions("active>paused;paused>active;cancelled>active,paused")
    with store.write() as conn:
        pledge = helpers.get_row(conn, "donation_pledges", pledge_id)
        if pledge["status"] not in allowed[to_status]:
            raise StateError(
                f"pledge {pledge_id} is {pledge['status']}; cannot move to {to_status}"
            )
        conn.execute(
            "UPDATE donation_pledges SET status = ?,"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (to_status, note, note, helpers.now_iso(), pledge_id),
        )
        helpers.audit(
            conn, actor, f"donations.pledge.{to_status}", "donation_pledges", pledge_id, ""
        )
        return pledge_detail(conn, pledge_id)


list_pledges = listing.detail_lister(
    "donation_pledges|next_due_on, id|status:str? donor_id:int? as_of:object",
    pledge_detail,
    ("day;choice:status;eq:donor_id", PLEDGE_STATUSES),
)


def merge_donors(
    store: Store, actor: str, *, source_id: int, target_id: int, note: str = ""
) -> entries.Record:
    """Merge a duplicate donor record into the surviving one.

    Donations and pledges move to the target; the source is archived
    so its history stays traceable. Consent is never widened by a
    merge: if either record said do-not-contact, the survivor does.
    """
    actor = helpers.require_actor(actor)
    note = validation.optional_text(note, "note")
    if source_id == target_id:
        raise ValidationError("a donor cannot be merged into themselves")
    with store.write() as conn:
        source = helpers.get_row(conn, "donors", source_id)
        target = helpers.get_row(conn, "donors", target_id)
        if source["status"] == "archived":
            raise StateError(f"donor {source_id} is archived; nothing to merge")
        if target["status"] == "archived":
            raise StateError(f"donor {target_id} is archived; merge into a live record")
        moved_donations = conn.execute(
            "UPDATE donations SET donor_id = ?, updated_at = ? WHERE donor_id = ?",
            (target_id, helpers.now_iso(), source_id),
        ).rowcount
        moved_pledges = conn.execute(
            "UPDATE donation_pledges SET donor_id = ?, updated_at = ? WHERE donor_id = ?",
            (target_id, helpers.now_iso(), source_id),
        ).rowcount
        do_not_contact = "do_not_contact" in (source["status"], target["status"])
        conn.execute(
            "UPDATE donors SET status = 'archived', consent_to_contact = 0, contact = '',"
            " note = CASE WHEN ? != '' THEN ? ELSE note END, updated_at = ? WHERE id = ?",
            (note, note, helpers.now_iso(), source_id),
        )
        if do_not_contact:
            helpers.update_fields(
                conn, "donors", target_id, status="do_not_contact", consent_to_contact=0, contact=""
            )
        helpers.audit(
            conn,
            actor,
            "donations.donor.merge",
            "donors",
            target_id,
            f"from={source_id} donations={moved_donations} pledges={moved_pledges}",
        )
        merged = donor_detail(conn, target_id)
        merged["merged_from_id"] = source_id
        merged["moved_donations"] = moved_donations
        merged["moved_pledges"] = moved_pledges
        return merged


def donations_report(
    store: Store, *, as_of: object = None, thank_target_days: int | None
) -> entries.Record:
    """Appeal progress, restrictions, pledges and thanking posture.

    ``thank_target_days`` is required explicitly: it is the clinic's
    own policy choice with no external source. ``None`` means the
    clinic has stated no target, so thank-overdue is not assessed
    (totals carry None) instead of judged against an invented 7.
    """
    if thank_target_days is not None:
        thank_target_days = validation.require_int(
            thank_target_days, "thank_target_days", minimum=0, maximum=3650
        )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    appeals = list_appeals(store, as_of=day)
    donations = list_donations(store, as_of=day, thank_target_days=thank_target_days)
    pledges = list_pledges(store, as_of=day)

    # Status as of the report day: a refund dated after it had not
    # happened yet, so that gift still counted as received then;
    # the refund itself belongs to its own month.
    def _refunded_by(d: entries.Record) -> bool:
        refunded_on = d.get("refunded_on")
        return d["status"] == "refunded" and (
            refunded_on is None or str(refunded_on) <= day.isoformat()
        )

    received = [
        d
        for d in donations
        if d["status"] == "received" or (d["status"] == "refunded" and not _refunded_by(d))
    ]
    by_restriction: entries.Counts = {}
    by_method: entries.Counts = {}
    for donation in received:
        by_restriction[str(donation["restriction"])] = by_restriction.get(
            str(donation["restriction"]), 0
        ) + int(donation["amount_cents"])
        by_method[str(donation["method"])] = by_method.get(str(donation["method"]), 0) + int(
            donation["amount_cents"]
        )
    return {
        "as_of": day.isoformat(),
        "thank_target_days": thank_target_days,
        "totals": {
            "appeals": len(appeals),
            "active_appeals": helpers.status_count(appeals, "active"),
            "overdue_open_appeals": sum(1 for a in appeals if a["overdue_open"]),
            "received_cents": sum(int(d["amount_cents"]) for d in received),
            "pending_cents": sum(
                int(d["amount_cents"]) for d in donations if d["status"] == "pending"
            ),
            "refunded_cents": sum(int(d["amount_cents"]) for d in donations if _refunded_by(d)),
            "anonymous_cents": sum(
                int(d["amount_cents"]) for d in received if d["donor_id"] is None
            ),
            "gift_aid_declared_cents": sum(
                int(d["amount_cents"]) for d in received if d["gift_aid_declared"]
            ),
            "unthanked": sum(
                1 for d in received if d["donor_id"] is not None and d["thanked_on"] is None
            ),
            "thank_overdue": (
                None
                if thank_target_days is None
                else sum(1 for d in donations if d["thank_overdue"])
            ),
            "active_pledges": helpers.status_count(pledges, "active"),
            "overdue_pledges": sum(1 for p in pledges if p["overdue"]),
            "pledged_monthly_equivalent_cents": sum(
                int(p["amount_cents"]) * 30 // _FREQUENCY_DAYS[str(p["frequency"])]
                for p in pledges
                if p["status"] == "active"
            ),
        },
        "by_restriction_cents": by_restriction,
        "by_method_cents": by_method,
        "appeals": appeals,
        "thank_overdue": [d for d in donations if d["thank_overdue"]],
        "overdue_pledges": [p for p in pledges if p["overdue"]],
        "pending_donations": [d for d in donations if d["status"] == "pending"],
    }
