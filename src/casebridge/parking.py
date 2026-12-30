"""Parking bays and permits.

Operations only. A permit grants one bay to one holder for a stated
date range; overlapping active permits for the same bay are refused,
as are permits on out-of-service bays. Staff permits name an active
staff member, other holders are named in holder_name. Revocation
requires a reason and frees the bay from the revocation date.
Holder names and vehicle registrations never export or appear in
reports or lists.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row
from .errors import RuleError, StateError, ValidationError
from .store import Store

BAY_KINDS = ("standard", "accessible", "visitor", "staff", "loading")
BAY_STATUSES = ("active", "out_of_service")
HOLDER_KINDS = ("staff", "visitor", "contractor", "volunteer")
PERMIT_STATUSES = ("active", "revoked")


def add_bay(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "standard",
    premises_id: int | None = None,
    location_detail: str = "",
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    kind = validation.require_choice(kind, "kind", BAY_KINDS)
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM parking_bays WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"parking bay {code} already exists")
        bay_id = helpers.insert_fields(
            conn,
            "parking_bays",
            "code premises_id kind location_detail note",
            (code, premises_id, kind, location_detail, note),
        )
        return audit_row(conn, actor, "parking.bay_add", "parking_bays", bay_id, code)


def set_bay_status(
    store: Store, actor: str, bay_id: int, *, status: str, note: str = ""
) -> entries.Record:
    actor, status = helpers.actor_choice(actor, status, "status", BAY_STATUSES)
    note = validation.optional_text(note, "note", max_len=500)
    with store.write() as conn:
        bay = helpers.get_row(conn, "parking_bays", bay_id)
        if bay["status"] == status:
            raise StateError(f"parking bay {bay_id} is already {status}")
        if status == "out_of_service":
            live = conn.execute(
                "SELECT COUNT(*) FROM parking_permits WHERE bay_id = ? AND status = 'active'"
                " AND ends_on >= date('now')",
                (bay_id,),
            ).fetchone()[0]
            if live:
                raise RuleError("cannot take a bay out of service with live permits")
        helpers.update_fields(
            conn, "parking_bays", bay_id, "status note", (status, note or bay["note"])
        )
        return audit_row(conn, actor, "parking.bay_status", "parking_bays", bay_id, status)


list_bays = listing.row_lister(
    "parking_bays|code, id|status:str? kind:str?",
    "id, code, premises_id, kind, status",
    ("choice:status;choice:kind", BAY_STATUSES, BAY_KINDS),
)


def add_permit(
    store: Store,
    actor: str,
    bay_id: int,
    *,
    starts_on: object,
    ends_on: object,
    holder_kind: str = "staff",
    staff_id: int | None = None,
    holder_name: str = "",
    vehicle_reg: str = "",
    note: str = "",
) -> entries.Record:
    actor, holder_kind = helpers.actor_choice(actor, holder_kind, "holder_kind", HOLDER_KINDS)
    starts = validation.parse_date(starts_on, "starts_on")
    ends = validation.parse_date(ends_on, "ends_on")
    helpers.require_order(ends, starts, "ends_on cannot be before starts_on")
    holder_name = validation.optional_text(holder_name, "holder_name", max_len=200)
    vehicle_reg = validation.optional_text(vehicle_reg, "vehicle_reg", max_len=30).upper()
    note = validation.optional_text(note, "note")
    if holder_kind == "staff" and staff_id is None:
        raise ValidationError("a staff permit must name staff_id")
    if holder_kind != "staff" and not holder_name:
        raise ValidationError(f"a {holder_kind} permit must name holder_name")
    with store.write() as conn:
        bay = helpers.get_row(conn, "parking_bays", bay_id)
        if bay["status"] != "active":
            raise StateError(f"parking bay {bay_id} is {bay['status']}")
        if staff_id is not None:
            helpers.active_staff(conn, staff_id)
        overlap = conn.execute(
            "SELECT id FROM parking_permits WHERE bay_id = ? AND status = 'active'"
            " AND starts_on <= ? AND ends_on >= ?",
            (bay_id, ends.isoformat(), starts.isoformat()),
        ).fetchone()
        if overlap:
            raise RuleError(
                f"bay {bay['code']} already has an active permit overlapping"
                f" {starts.isoformat()}..{ends.isoformat()}"
            )
        permit_id = helpers.insert_fields(
            conn,
            "parking_permits",
            "bay_id holder_kind staff_id holder_name vehicle_reg starts_on ends_on note",
            (bay_id, holder_kind, staff_id, holder_name, vehicle_reg, starts, ends, note),
        )
        return audit_row(
            conn, actor, "parking.permit_add", "parking_permits", permit_id, holder_kind
        )


def revoke_permit(
    store: Store, actor: str, permit_id: int, *, reason: str, revoked_on: object = None
) -> entries.Record:
    actor, reason = helpers.actor_text(actor, reason, "reason", 500)
    day = (
        validation.parse_date(revoked_on, "revoked_on") if revoked_on is not None else date.today()
    )
    validation.require_not_future(day, "revoked_on")
    with store.write() as conn:
        permit = helpers.get_row(conn, "parking_permits", permit_id)
        if permit["status"] != "active":
            raise StateError(f"parking permit {permit_id} is {permit['status']}")
        helpers.require_order(day, permit["starts_on"], "revoked_on cannot be before starts_on")
        helpers.update_fields(
            conn,
            "parking_permits",
            permit_id,
            "status revoked_on revoke_reason",
            ("revoked", day, reason),
        )
        return audit_row(conn, actor, "parking.permit_revoke", "parking_permits", permit_id)


def _derive_permit(entry: entries.Record, day: date) -> None:
    # A revocation dated after the report day had not happened on that
    # day: the permit still stood then, and the bay was not free.
    revoked_on = helpers.row_text(entry, "revoked_on")
    if entry["status"] == "revoked" and revoked_on > day.isoformat():
        entry["status"] = "active"
    entry["live"] = bool(
        entry["status"] == "active"
        and helpers.row_text(entry, "starts_on")
        <= day.isoformat()
        <= helpers.row_text(entry, "ends_on")
    )
    entry["expired"] = bool(
        entry["status"] == "active" and helpers.row_text(entry, "ends_on") < day.isoformat()
    )


def list_permits(
    store: Store,
    *,
    bay_id: int | None = None,
    status: str | None = None,
    as_of: object = None,
) -> list[entries.Record]:
    """Permits in the status they held on the as-of day.

    The status filter matches that day's status, so a permit
    revoked in April still lists as active in March and does not
    list as revoked until its revocation day.
    """
    if status is not None:
        status = validation.require_choice(status, "status", PERMIT_STATUSES)
    day = validation.as_of_day(as_of)
    clauses: list[str] = []
    params: list[object] = []
    if bay_id is not None:
        helpers.get_row(store.conn, "parking_bays", bay_id)
        clauses.append("bay_id = ?")
        params.append(bay_id)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = store.conn.execute(
        "SELECT id, bay_id, holder_kind, staff_id, starts_on, ends_on,"
        f" status, revoked_on FROM parking_permits{where}"
        " ORDER BY starts_on, id",
        params,
    ).fetchall()
    permits = [dict(row) for row in rows]
    for permit in permits:
        _derive_permit(permit, day)
    if status is not None:
        permits = [permit for permit in permits if permit["status"] == status]
    return permits


def parking_report(
    store: Store, *, as_of: object = None, expiring_within_days: int = 14
) -> entries.Record:
    day = validation.as_of_day(as_of)
    expiring_within_days = validation.require_int(
        expiring_within_days, "expiring_within_days", 0, 365
    )
    bays = list_bays(store)
    permits = list_permits(store, as_of=day)
    live_bay_ids = {helpers.row_int(p, "bay_id") for p in permits if p["live"]}
    horizon = (day + timedelta(days=expiring_within_days)).isoformat()
    expiring = [
        p
        for p in permits
        if p["status"] == "active" and day.isoformat() <= helpers.row_text(p, "ends_on") <= horizon
    ]
    free = [
        b for b in bays if b["status"] == "active" and helpers.row_int(b, "id") not in live_bay_ids
    ]
    return {
        "as_of": day.isoformat(),
        "bays": bays,
        "free_bays": free,
        "live_permits": entries.select(permits, "live"),
        "expiring_permits": expiring,
        "expired_permits": entries.select(permits, "expired"),
        "totals": {
            "bays": len(bays),
            "active_bays": entries.count(bays, "status=active"),
            "free_bays": len(free),
            "live_permits": entries.count(permits, "live"),
            "expiring_permits": len(expiring),
            "accessible_free": entries.count(free, "kind=accessible"),
        },
    }
