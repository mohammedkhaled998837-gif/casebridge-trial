"""Waitlist and triage queues for screened intakes.

When the clinic cannot accept everyone it screens, intakes wait in a
queue (one per issue area by default). Ranking is explicit and
auditable: urgency points plus aging points for every day waited, so
a low-urgency intake is never starved forever by newer emergencies,
and staff can explain exactly why one person was offered a place
before another. Offers expire; expiry returns the entry to waiting
with its original enqueue date, so aging credit is never lost.

This is queue administration only. Scores order offers; they do not
assess merits or eligibility, which remain staff decisions recorded
through screening and acceptance.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .audit_tail import expire_sweep
from .entries import OptRecord, OptText, Record
from .errors import RuleError, StateError
from .store import Store
from .waitlist_triage import (
    _entry_detail,
    _weights,
    triage_score as triage_score,  # re-exported
    weighted,
)

WAITLIST_STATUSES = ("waiting", "offered", "accepted", "removed")
QUEUEABLE_INTAKE_STATUSES = ("screening", "conflict_pending")


def _enqueue(
    store: Store,
    actor: str,
    *,
    intake_id: int,
    enqueued_on: object,
    weights: dict[str, int],
    queue: OptText = None,
) -> Record:
    """Place a screened intake on its issue-area queue (or a named one)."""
    actor = helpers.require_actor(actor)
    validated = _weights(weights)
    enqueued = validation.require_not_future(
        validation.parse_date(enqueued_on, "enqueued_on"), "enqueued_on"
    )
    with store.write() as conn:
        intake = helpers.get_row(conn, "intakes", intake_id)
        if intake["status"] not in QUEUEABLE_INTAKE_STATUSES:
            raise StateError(
                f"intake {intake_id} is {intake['status']}; screen it before waitlisting"
            )
        queue_name = (
            validation.require_choice(queue, "queue", validation.ISSUE_AREAS)
            if queue
            else intake["issue_area"]
        )
        if queue_name != intake["issue_area"]:
            raise RuleError(
                f"queue {queue_name} does not match the intake issue area {intake['issue_area']}"
            )
        if enqueued.isoformat() < str(intake["received_on"]):
            raise RuleError("enqueued_on cannot be before the intake was received")
        existing = conn.execute(
            "SELECT id, status FROM waitlist_entries WHERE intake_id = ?", (intake_id,)
        ).fetchone()
        if existing is not None and existing["status"] != "removed":
            raise RuleError(
                f"intake {intake_id} is already on the waitlist"
                f" (entry {existing['id']}, {existing['status']})"
            )
        if existing is not None:  # removed: re-register same entry
            helpers.update_fields(
                conn,
                "waitlist_entries",
                existing["id"],
                status="waiting",
                queue=queue_name,
                enqueued_on=enqueued.isoformat(),
                offered_on=None,
                offer_expires_on=None,
                decision_reason="",
            )
            helpers.audit(
                conn,
                actor,
                "waitlist.reenqueue",
                "waitlist_entries",
                int(existing["id"]),
                queue_name,
            )
            return _entry_detail(conn, int(existing["id"]), enqueued, validated)
        entry_id = helpers.insert_fields(
            conn,
            "waitlist_entries",
            intake_id=intake_id,
            queue=queue_name,
            status="waiting",
            enqueued_on=enqueued.isoformat(),
        )
        helpers.audit(conn, actor, "waitlist.enqueue", "waitlist_entries", entry_id, queue_name)
        return _entry_detail(conn, entry_id, enqueued, validated)


def _list_waitlist(
    store: Store,
    *,
    weights: dict[str, int],
    queue: OptText = None,
    status: OptText = None,
    as_of: object = None,
) -> list[Record]:
    """Entries ranked by triage score, then longest waiting, then id."""
    validated = _weights(weights)
    day = validation.as_of_day(as_of)
    if queue is not None:
        validation.require_choice(queue, "queue", validation.ISSUE_AREAS)
    if status is not None:
        validation.require_choice(status, "status", WAITLIST_STATUSES)
    entries = listing.detail_list(
        store,
        "waitlist_entries|id",
        lambda conn, entry_id, as_of: _entry_detail(conn, entry_id, as_of, validated),
        (("day", day), ("clause_date", "enqueued_on <= ?", day, "as_of"), ("eq", "queue", queue)),
    )
    for entry in entries:
        # An offer made after the report day had not happened yet on
        # that day: the entry was still waiting, with no offer dates.
        if entry["status"] == "offered" and str(entry["offered_on"] or "") > day.isoformat():
            entry["status"] = "waiting"
            entry["offered_on"] = None
            entry["offer_expires_on"] = None
    if status is not None:
        entries = [entry for entry in entries if entry["status"] == status]
    entries.sort(key=lambda e: (-e["score"], e["enqueued_on"], e["id"]))
    for position, entry in enumerate(entries, start=1):
        entry["position"] = position
    return entries


def _offerable(entry: Record) -> OptText:
    """Why this entry cannot be offered a place yet, or None if it can."""
    if entry["status"] != "waiting":
        return f"entry is {entry['status']}"
    if entry["intake_status"] not in QUEUEABLE_INTAKE_STATUSES:
        return f"intake is {entry['intake_status']}"
    if entry["conflict_status"] == "hit":
        return "conflict check has a hit"
    if entry["eligibility"] == "over":
        return "household income is over the eligibility band"
    return None


def _offer_next(
    store: Store,
    actor: str,
    *,
    offered_on: object,
    weights: dict[str, int],
    queue: OptText = None,
    valid_days: int | None = None,
    places_available: int | None = None,
) -> Record:
    """Offer a place to the highest-ranked offerable waiting entry.

    Entries blocked by a conflict hit or over-band income are skipped
    (and reported), never silently dropped from the queue.
    """
    actor = helpers.require_actor(actor)
    validated = _weights(weights)
    offered = validation.require_not_future(
        validation.parse_date(offered_on, "offered_on"), "offered_on"
    )
    if valid_days is None:
        raise RuleError(
            "valid_days is a clinic choice; state how long the offer stays open, none is assumed"
        )
    valid_days = validation.require_int(valid_days, "valid_days", minimum=1, maximum=90)
    if places_available is not None and places_available < 1:
        raise RuleError(
            "no places available (capacity full); offer refused "
            "instead of promising a place the clinic cannot serve"
        )
    with store.write() as conn:
        ranked = _list_waitlist(
            store, weights=weights, queue=queue, status="waiting", as_of=offered
        )
        skipped: list[Record] = []
        chosen: OptRecord = None
        for entry in ranked:
            if offered.isoformat() < str(entry["enqueued_on"]):
                raise RuleError("offered_on cannot be before the entry was enqueued")
            # The ranked view presents an entry offered after the
            # offered day as waiting then; a new offer must still not
            # overwrite an offer that already stands today.
            raw_status = helpers.get_row(conn, "waitlist_entries", int(entry["id"]))["status"]
            reason = f"entry is {raw_status}" if raw_status != "waiting" else _offerable(entry)
            if reason is None:
                chosen = entry
                break
            skipped.append({"entry_id": entry["id"], "reason": reason})
        if chosen is None:
            raise RuleError("no offerable waiting entries in this queue")
        expires = offered + timedelta(days=valid_days)
        helpers.update_fields(
            conn,
            "waitlist_entries",
            chosen["id"],
            status="offered",
            offered_on=offered.isoformat(),
            offer_expires_on=expires.isoformat(),
        )
        helpers.audit(
            conn,
            actor,
            "waitlist.offer",
            "waitlist_entries",
            int(chosen["id"]),
            f"queue={chosen['queue']} score={chosen['score']} expires={expires.isoformat()}",
        )
        result = _entry_detail(conn, int(chosen["id"]), offered, validated)
        result["skipped"] = skipped
        return result


def expire_offers(store: Store, actor: str, *, as_of: object) -> Record:
    """Return lapsed offers to waiting, keeping original aging credit."""
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(validation.parse_date(as_of, "as_of"), "as_of")
    with store.write() as conn:
        expired = expire_sweep(
            conn,
            actor,
            "waitlist_entries",
            "status = 'offered' AND offer_expires_on < ?",
            day,
            "waitlist.offer_expired",
            status="waiting",
            offered_on=None,
            offer_expires_on=None,
        )
        return {"as_of": day.isoformat(), "expired_entry_ids": expired, "count": len(expired)}


def _accept_offer(
    store: Store,
    actor: str,
    entry_id: int,
    *,
    title: str,
    opened_on: object,
    weights: dict[str, int],
    lead_staff_id: int | None = None,
) -> Record:
    """Accept an offered entry: opens the matter via intake acceptance."""
    from .intakes import accept_intake

    actor = helpers.require_actor(actor)
    validated = _weights(weights)
    opened = validation.require_not_future(
        validation.parse_date(opened_on, "opened_on"), "opened_on"
    )
    with store.write() as conn:
        entry = helpers.get_row(conn, "waitlist_entries", entry_id)
        if entry["status"] != "offered":
            raise StateError(f"waitlist entry {entry_id} is {entry['status']}; not offered")
        if entry["offer_expires_on"] and opened.isoformat() > entry["offer_expires_on"]:
            raise StateError(
                f"offer for entry {entry_id} expired on {entry['offer_expires_on']};"
                " expire it and re-offer"
            )
        matter = accept_intake(
            store,
            actor,
            int(entry["intake_id"]),
            title=title,
            opened_on=opened,
            lead_staff_id=lead_staff_id,
        )
        helpers.update_fields(conn, "waitlist_entries", entry_id, status="accepted")
        helpers.audit(
            conn, actor, "waitlist.accept", "waitlist_entries", entry_id, f"matter={matter['id']}"
        )
        result = _entry_detail(conn, entry_id, opened, validated)
        result["matter"] = matter
        return result


def _remove_entry(
    store: Store, actor: str, entry_id: int, *, reason: str, weights: dict[str, int]
) -> Record:
    """Remove a waiting/offered entry with a recorded reason."""
    actor = helpers.require_actor(actor)
    validated = _weights(weights)
    reason = validation.optional_text(reason, "reason")
    if not reason:
        raise RuleError("removing a waitlist entry requires a reason")
    with store.write() as conn:
        entry = helpers.get_row(conn, "waitlist_entries", entry_id)
        if entry["status"] not in ("waiting", "offered"):
            raise StateError(f"waitlist entry {entry_id} is {entry['status']}; cannot remove")
        helpers.update_fields(
            conn, "waitlist_entries", entry_id, status="removed", decision_reason=reason
        )
        helpers.audit(conn, actor, "waitlist.remove", "waitlist_entries", entry_id, reason)
        return _entry_detail(conn, entry_id, date.today(), validated)


def waitlist_report(store: Store, *, as_of: object = None) -> list[Record]:
    """Per-queue waiting/offered counts and the longest current wait."""
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    rows = store.conn.execute(
        "SELECT queue,"
        " SUM(CASE WHEN status = 'waiting'"
        " OR (status = 'offered' AND offered_on > ?) THEN 1 ELSE 0 END) AS waiting,"
        " SUM(CASE WHEN status = 'offered' AND offered_on <= ?"
        " THEN 1 ELSE 0 END) AS offered,"
        " SUM(CASE WHEN status = 'accepted' THEN 1 ELSE 0 END) AS accepted,"
        " MIN(CASE WHEN status = 'waiting'"
        " OR (status = 'offered' AND offered_on > ?) THEN enqueued_on END)"
        " AS longest_waiting_since"
        " FROM waitlist_entries WHERE enqueued_on <= ?"
        " GROUP BY queue ORDER BY queue",
        (day.isoformat(), day.isoformat(), day.isoformat(), day.isoformat()),
    ).fetchall()
    report = helpers.rows_dict(rows)
    for row in report:
        since = row["longest_waiting_since"]
        row["longest_wait_days"] = max(0, (day - date.fromisoformat(since)).days) if since else None
        row["as_of"] = day.isoformat()
    return report


# Public operations: weighted() restores the ten named weight
# parameters in each signature; see waitlist_triage.
enqueue = weighted(_enqueue)
list_waitlist = weighted(_list_waitlist)
offer_next = weighted(_offer_next)
accept_offer = weighted(_accept_offer)
remove_entry = weighted(_remove_entry)
