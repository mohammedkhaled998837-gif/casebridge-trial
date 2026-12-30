"""First-aid equipment: kits, defibrillators and eye-wash stations.

Operations only. Equipment is registered by kind and premises with
a check interval; a failed check takes the item out of service in
the same transaction and only a later passing check returns it.
A pass cannot list missing items and a fail must name what is
wrong. Recording a use flags the item as needing restock, and a
passing check only clears that flag when it records a restock, so
a used kit is never silently relied on. Defibrillator pad and
battery expiry dates apply to defibrillators only. Location detail
and missing-item text never export or appear in reports.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("kit", "aed", "eyewash", "shower", "burn_kit")
STATUSES = validation.SERVICE_STATUSES
OUTCOMES = validation.PASS_FAIL


def _equipment_flags(conn: Conn, item: Record, day: date, equipment_id: int) -> None:
    helpers.derive_due(
        item, day, "last_checked_on check_interval_days next_check_due_on check_overdue"
    )
    item["pads_expired"] = bool(
        item["pads_expiry_on"] and str(item["pads_expiry_on"]) < day.isoformat()
    )
    item["battery_expired"] = bool(
        item["battery_expiry_on"] and str(item["battery_expiry_on"]) < day.isoformat()
    )
    item["ready"] = bool(
        item["status"] == "in_service"
        and not item["restock_required"]
        and not item["pads_expired"]
        and not item["battery_expired"]
    )


equipment_detail = listing.detail_maker(
    "first_aid_equipment", _equipment_flags, id_name="equipment_id"
)


def add_equipment(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "kit",
    premises_id: int | None = None,
    location_detail: str = "",
    installed_on: object = None,
    pads_expiry_on: object = None,
    battery_expiry_on: object = None,
    check_interval_days: int = 30,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    kind = validation.require_choice(kind, "kind", KINDS)
    check_interval_days = validation.require_int(
        check_interval_days, "check_interval_days", 1, 1095
    )
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    installed = validation.optional_date(installed_on, "installed_on")
    if installed is not None:
        validation.require_not_future(installed, "installed_on")
    pads = validation.optional_date(pads_expiry_on, "pads_expiry_on")
    battery = (
        validation.parse_date(battery_expiry_on, "battery_expiry_on")
        if battery_expiry_on is not None
        else None
    )
    if kind != "aed" and (pads is not None or battery is not None):
        raise ValidationError("pad and battery expiry apply to defibrillators only")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM first_aid_equipment WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"first-aid equipment {code} already exists")
        equipment_id = helpers.insert_audited(
            conn,
            actor,
            "first_aid_equipment",
            "first_aid.equipment_add",
            "code kind premises_id location_detail installed_on pads_expiry_on "
            "battery_expiry_on check_interval_days note",
            (
                code,
                kind,
                premises_id,
                location_detail,
                installed.isoformat() if installed else None,
                pads.isoformat() if pads else None,
                battery.isoformat() if battery else None,
                check_interval_days,
                note,
            ),
            audit_detail=code,
        )
        return equipment_detail(conn, equipment_id)


def record_check(
    store: Store,
    actor: str,
    equipment_id: int,
    *,
    checked_by_staff_id: int,
    outcome: str,
    checked_on: object = None,
    missing_items: str = "",
    restocked: bool = False,
    note: str = "",
) -> Record:
    actor, outcome, day, missing_items = helpers.transition_inputs(
        actor, outcome, OUTCOMES, checked_on, missing_items, "outcome/checked_on/missing_items"
    )
    validation.require_not_future(day, "checked_on")
    note = validation.optional_text(note, "note")
    if outcome == "pass" and missing_items:
        raise ValidationError("a passing check cannot list missing items")
    if outcome == "fail" and not missing_items:
        raise ValidationError("a failing check must name what is missing or wrong")
    with store.write() as conn:
        item = helpers.get_row(conn, "first_aid_equipment", equipment_id)
        if item["status"] == "retired":
            raise StateError(f"first-aid equipment {equipment_id} is retired")
        helpers.active_staff(conn, checked_by_staff_id)
        if item["last_checked_on"] and day.isoformat() < str(item["last_checked_on"]):
            raise ValidationError("checked_on cannot be before the last check")
        cur = conn.execute(
            "INSERT INTO first_aid_checks (equipment_id, checked_by_staff_id, checked_on,"
            " outcome, missing_items, restocked, note, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                equipment_id,
                checked_by_staff_id,
                day.isoformat(),
                outcome,
                missing_items,
                int(restocked),
                note,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        check_id = helpers.last_id(cur)
        if outcome == "fail":
            status = "out_of_service"
            restock_required = int(item["restock_required"])
        else:
            status = "in_service"
            restock_required = 0 if restocked else int(item["restock_required"])
        conn.execute(
            "UPDATE first_aid_equipment SET status = ?, last_checked_on = ?,"
            " restock_required = ?, updated_at = ? WHERE id = ?",
            (status, day.isoformat(), restock_required, helpers.now_iso(), equipment_id),
        )
        return audited(
            conn,
            actor,
            f"first_aid.check_{outcome}",
            "first_aid_checks",
            check_id,
            equipment_detail,
            "",
            as_of=day,
            detail_id=equipment_id,
        )


def record_use(
    store: Store,
    actor: str,
    equipment_id: int,
    *,
    reported_by_staff_id: int,
    used_on: object = None,
    note: str = "",
) -> Record:
    """Record a use; the item then needs a restock before it is ready."""
    actor, day, note = helpers.actor_day_note(actor, used_on, "used_on", note)
    validation.require_not_future(day, "used_on")
    with store.write() as conn:
        item = helpers.get_row(conn, "first_aid_equipment", equipment_id)
        if item["status"] == "retired":
            raise StateError(f"first-aid equipment {equipment_id} is retired")
        helpers.active_staff(conn, reported_by_staff_id)
        cur = conn.execute(
            "INSERT INTO first_aid_uses (equipment_id, reported_by_staff_id, used_on,"
            " note, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                equipment_id,
                reported_by_staff_id,
                day.isoformat(),
                note,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        use_id = helpers.last_id(cur)
        conn.execute(
            "UPDATE first_aid_equipment SET restock_required = 1, updated_at = ? WHERE id = ?",
            (helpers.now_iso(), equipment_id),
        )
        return audited(
            conn,
            actor,
            "first_aid.use",
            "first_aid_uses",
            use_id,
            equipment_detail,
            "",
            as_of=day,
            detail_id=equipment_id,
        )


def retire_equipment(store: Store, actor: str, equipment_id: int, *, note: str) -> Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        item = helpers.get_row(conn, "first_aid_equipment", equipment_id)
        if item["status"] == "retired":
            raise StateError(f"first-aid equipment {equipment_id} is already retired")
        conn.execute(
            "UPDATE first_aid_equipment SET status = 'retired', note = ?, updated_at = ?"
            " WHERE id = ?",
            (note, helpers.now_iso(), equipment_id),
        )
        return audited(
            conn, actor, "first_aid.retire", "first_aid_equipment", equipment_id, equipment_detail
        )


list_equipment = listing.detail_lister(
    "first_aid_equipment|code, id|status:str? kind:str? as_of:object",
    equipment_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


list_checks = listing.row_lister(
    "first_aid_checks|checked_on, id|equipment_id:int!",
    "id, equipment_id, checked_by_staff_id, checked_on, outcome, restocked",
    "parent_only:first_aid_equipment:equipment_id;eq:equipment_id",
)


def _first_aid_report_body(store: Store, day: date) -> Record:
    items = list_equipment(store, as_of=day)
    # Report entries omit location detail and missing-item text.
    entries = [
        {
            "equipment_id": i["id"],
            "code": i["code"],
            "kind": i["kind"],
            "premises_id": i["premises_id"],
            "status": i["status"],
            "last_checked_on": i["last_checked_on"],
            "next_check_due_on": i["next_check_due_on"],
            "check_overdue": i["check_overdue"],
            "restock_required": helpers.row_bool(i, "restock_required"),
            "pads_expired": i["pads_expired"],
            "battery_expired": i["battery_expired"],
            "ready": i["ready"],
        }
        for i in items
    ]
    premises_rows = store.conn.execute(
        "SELECT id, name FROM premises WHERE active = 1 ORDER BY id"
    ).fetchall()
    without_kit: list[Record] = []
    without_aed: list[Record] = []
    for premises in premises_rows:
        ready_here = [e for e in entries if e["premises_id"] == premises["id"] and e["ready"]]
        if not any(e["kind"] == "kit" for e in ready_here):
            without_kit.append({"premises_id": premises["id"], "name": premises["name"]})
        if not any(e["kind"] == "aed" for e in ready_here):
            without_aed.append({"premises_id": premises["id"], "name": premises["name"]})
    return {
        "as_of": day.isoformat(),
        "equipment": entries,
        "check_overdue": [e for e in entries if e["check_overdue"]],
        "out_of_service": [e for e in entries if e["status"] == "out_of_service"],
        "restock_required": [e for e in entries if e["restock_required"]],
        "premises_without_ready_kit": without_kit,
        "premises_without_ready_aed": without_aed,
        "totals": {
            "equipment": len(entries),
            "ready": sum(1 for e in entries if e["ready"]),
            "out_of_service": sum(1 for e in entries if e["status"] == "out_of_service"),
            **helpers.flag_totals(entries, "check_overdue restock_required"),
            "retired": sum(1 for e in entries if e["status"] == "retired"),
        },
    }


first_aid_report = listing.report_maker(_first_aid_report_body)
