"""Limitation-date diary: staff-entered key dates with warning windows.

Operations only, and deliberately narrow: the key date is entered by
clinic staff from their own file. Casebridge never calculates a
limitation period, never checks whether a date is legally correct,
and gives no advice. It only diaries the date, surfaces warning
windows before it, records who acknowledged it and when, and
escalates entries nobody has acknowledged as the date approaches.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Counts, OptText, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

ENTRY_STATUSES = ("open", "actioned", "closed", "superseded")


def _parse_warning_days(value: object) -> list[int]:
    if value is None:
        raise ValidationError(
            "warning_days is required: the clinic's own warning offsets "
            "in days before the key date, e.g. 45,10 — the program invents none"
        )
    if isinstance(value, str):
        parts: list[object] = [p for p in value.split(",") if p.strip()]
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        raise ValidationError("warning_days must be a comma-separated list of day offsets")
    offsets: set[int] = set()
    for part in parts:
        try:
            offset = int(str(part).strip())
        except ValueError:
            raise ValidationError("warning_days offsets must be whole numbers") from None
        if isinstance(part, bool) or not 0 <= offset <= 3650:
            raise ValidationError("warning_days offsets must be between 0 and 3650")
        offsets.add(offset)
    if not offsets:
        raise ValidationError("warning_days must name at least one offset")
    return sorted(offsets, reverse=True)


def _band(days_remaining: int, offsets: list[int]) -> str:
    if days_remaining < 0:
        return "overdue"
    if days_remaining <= min(offsets):
        return "critical"
    if days_remaining <= max(offsets):
        return "warning"
    return "watch"


def entry_detail(conn: Conn, entry_id: int, *, as_of: date | None = None) -> Record:
    entry = helpers.row_dict(helpers.get_row(conn, "limitation_entries", entry_id))
    day = as_of or date.today()
    key = date.fromisoformat(str(entry["key_date"]))
    offsets = [int(p) for p in str(entry["warning_days"]).split(",") if p]
    entry["warning_offsets"] = offsets
    entry["days_remaining"] = (key - day).days
    entry["band"] = (
        _band(entry["days_remaining"], offsets) if entry["status"] == "open" else (entry["status"])
    )
    upcoming = [key - timedelta(days=o) for o in offsets if key - timedelta(days=o) >= day]
    entry["next_warning_on"] = min(upcoming).isoformat() if upcoming else None
    acks = helpers.select_rows(
        conn,
        "limitation_acknowledgements WHERE entry_id = ? ORDER BY acknowledged_on, id",
        (entry_id,),
    )
    entry["acknowledgements"] = acks
    entry["last_acknowledged_on"] = acks[-1]["acknowledged_on"] if acks else None
    # Escalate when inside the tightest warning window (or overdue)
    # and nobody has acknowledged since that window opened.
    window_opened = key - timedelta(days=min(offsets))
    entry["escalated"] = bool(
        entry["status"] == "open"
        and day >= window_opened
        and (not acks or date.fromisoformat(str(acks[-1]["acknowledged_on"])) < window_opened)
    )
    return entry


def add_entry(
    store: Store,
    actor: str,
    *,
    matter_id: int,
    label: str,
    key_date: object,
    source_note: str = "",
    owner_staff_id: int | None = None,
    warning_days: object,
) -> Record:
    actor, label = helpers.actor_text(actor, label, "label")
    key = validation.parse_date(key_date, "key_date")
    source_note = validation.optional_text(source_note, "source_note")
    offsets = _parse_warning_days(warning_days)
    with store.write() as conn:
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise RuleError(f"matter {matter_id} is closed; cannot diary a new key date")
        if owner_staff_id is not None:
            owner = helpers.get_row(conn, "staff", owner_staff_id)
            if not owner["active"]:
                raise RuleError(f"staff {owner_staff_id} is inactive")
        entry_id = helpers.insert_audited(
            conn,
            actor,
            "limitation_entries",
            "limitation.add",
            "matter_id label key_date source_note owner_staff_id warning_days",
            (
                matter_id,
                label,
                key.isoformat(),
                source_note,
                owner_staff_id,
                ",".join(str(o) for o in offsets),
            ),
            audit_detail=f"matter={matter_id} key_date={key.isoformat()}",
        )
        return entry_detail(conn, entry_id)


list_entries = listing.detail_lister(
    "limitation_entries|key_date, id|matter_id:int? status:str? owner_staff_id:int? as_of:object",
    entry_detail,
    ("day;parent:matter_id:matters;choice:status;parent:owner_staff_id:staff", ENTRY_STATUSES),
)


def acknowledge_entry(
    store: Store,
    actor: str,
    entry_id: int,
    *,
    staff_id: int | None = None,
    on: object = None,
    note: str = "",
) -> Record:
    actor, day, note = helpers.actor_day_note(actor, on, "on", note)
    with store.write() as conn:
        entry = helpers.get_row(conn, "limitation_entries", entry_id)
        if entry["status"] != "open":
            raise StateError(
                f"limitation entry {entry_id} is {entry['status']}; cannot acknowledge"
            )
        helpers.check_ref(conn, "staff", staff_id)
        cur = conn.execute(
            "INSERT INTO limitation_acknowledgements (entry_id, staff_id, acknowledged_on,"
            " note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (entry_id, staff_id, day.isoformat(), note, helpers.now_iso(), helpers.now_iso()),
        )
        helpers.audit(
            conn,
            actor,
            "limitation.acknowledge",
            "limitation_entries",
            entry_id,
            f"ack={helpers.last_id(cur)}",
        )
        return entry_detail(conn, entry_id, as_of=day)


def resolve_entry(
    store: Store,
    actor: str,
    entry_id: int,
    *,
    to_status: str,
    on: object = None,
    close_note: str = "",
) -> Record:
    """Mark actioned/closed. Superseding has its own function."""
    actor, to_status, day = helpers.choice_day_inputs(
        actor, to_status, ("actioned", "closed"), on, "status/on"
    )
    close_note = validation.optional_text(close_note, "close_note")
    if not close_note:
        raise ValidationError("close_note is required: record what was done or why it closed")
    with store.write() as conn:
        entry = helpers.get_row(conn, "limitation_entries", entry_id)
        if entry["status"] != "open":
            raise StateError(f"limitation entry {entry_id} is {entry['status']}")
        helpers.update_audited(
            conn,
            actor,
            "limitation_entries",
            entry_id,
            "limitation.resolve",
            "status closed_on close_note",
            (to_status, day.isoformat(), close_note),
            audit_detail=to_status,
        )
        return entry_detail(conn, entry_id, as_of=day)


def supersede_entry(
    store: Store,
    actor: str,
    entry_id: int,
    *,
    key_date: object,
    label: OptText = None,
    source_note: str = "",
    warning_days: object = None,
) -> Record:
    """Replace an entry with a corrected date, keeping the chain."""
    actor, key = helpers.actor_date(actor, key_date, "key_date")
    source_note = validation.optional_text(source_note, "source_note")
    if not source_note:
        raise ValidationError("source_note is required when superseding a diary date")
    with store.write() as conn:
        entry = helpers.get_row(conn, "limitation_entries", entry_id)
        if entry["status"] != "open":
            raise StateError(f"limitation entry {entry_id} is {entry['status']}")
        offsets = (
            _parse_warning_days(warning_days)
            if warning_days is not None
            else [int(p) for p in str(entry["warning_days"]).split(",") if p]
        )
        cur = conn.execute(
            "INSERT INTO limitation_entries (matter_id, label, key_date, source_note,"
            " owner_staff_id, warning_days, supersedes_id, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                int(entry["matter_id"]),
                validation.require_text(label, "label") if label else entry["label"],
                key.isoformat(),
                source_note,
                entry["owner_staff_id"],
                ",".join(str(o) for o in offsets),
                entry_id,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        new_id = helpers.last_id(cur)
        conn.execute(
            "UPDATE limitation_entries SET status = 'superseded', closed_on = ?,"
            " close_note = ?, updated_at = ? WHERE id = ?",
            (
                date.today().isoformat(),
                f"superseded by entry {new_id}",
                helpers.now_iso(),
                entry_id,
            ),
        )
        helpers.audit(
            conn,
            actor,
            "limitation.supersede",
            "limitation_entries",
            new_id,
            f"supersedes={entry_id}",
        )
        return entry_detail(conn, new_id)


def _diary_report_body(store: Store, day: date) -> Record:
    entries = list_entries(store, status="open", as_of=day)
    bands = {
        band: [e for e in entries if e["band"] == band]
        for band in ("overdue", "critical", "warning", "watch")
    }
    unacknowledged = [e for e in entries if not e["acknowledgements"]]
    escalated = [e for e in entries if e["escalated"]]
    by_owner: Counts = {}
    for entry in entries:
        key = str(entry["owner_staff_id"]) if entry["owner_staff_id"] else "unassigned"
        by_owner[key] = by_owner.get(key, 0) + 1
    return {
        "as_of": day.isoformat(),
        "totals": {
            "open": len(entries),
            "overdue": len(bands["overdue"]),
            "critical": len(bands["critical"]),
            "warning": len(bands["warning"]),
            "watch": len(bands["watch"]),
            "unacknowledged": len(unacknowledged),
            "escalated": len(escalated),
        },
        "overdue": bands["overdue"],
        "critical": bands["critical"],
        "escalated": escalated,
        "unacknowledged": unacknowledged,
        "open_by_owner": by_owner,
        "next_key_date": entries[0]["key_date"] if entries else None,
    }


diary_report = listing.report_maker(_diary_report_body)
