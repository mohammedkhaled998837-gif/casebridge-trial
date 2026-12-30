"""Fire safety equipment, checks and evacuation drills.

Operations only. Equipment is registered by kind and premises with
a check interval and optional service due date; a failed check
takes it out of service in the same transaction and only a later
passing check returns it. A pass cannot list a fault and a fail
must name one. Drills record evacuation time and participants;
a drill with issues stays open with a follow-up date until closed
by staff, a satisfactory drill closes immediately. Location detail,
fault text and drill issues never export or appear in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audit_row, audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("extinguisher", "alarm_panel", "call_point", "emergency_light", "fire_blanket", "detector")
STATUSES = validation.SERVICE_STATUSES
OUTCOMES = validation.PASS_FAIL
DRILL_OUTCOMES = ("satisfactory", "issues_found")
DRILL_STATUSES = ("open", "closed")


def _equipment_flags(
    conn: entries.Conn, item: entries.Record, day: date, equipment_id: int
) -> None:
    helpers.derive_due(
        item, day, "last_checked_on check_interval_days next_check_due_on check_overdue"
    )
    item["service_overdue"] = bool(
        item["status"] != "retired"
        and item["service_due_on"]
        and str(item["service_due_on"]) < day.isoformat()
    )
    item["ready"] = bool(
        item["status"] == "in_service" and not item["check_overdue"] and not item["service_overdue"]
    )


equipment_detail = listing.detail_maker("fire_equipment", _equipment_flags, id_name="equipment_id")


def add_equipment(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "extinguisher",
    premises_id: int | None = None,
    location_detail: str = "",
    installed_on: object = None,
    service_due_on: object = None,
    check_interval_days: int = 30,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    kind, check_interval_days = helpers.choice_int(
        kind, "kind", KINDS, check_interval_days, "check_interval_days", 1, 1095
    )
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    installed = validation.optional_date(installed_on, "installed_on")
    if installed is not None:
        validation.require_not_future(installed, "installed_on")
    service = validation.optional_date(service_due_on, "service_due_on")
    helpers.require_order(service, installed, "service_due_on cannot be before installed_on")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM fire_equipment WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"fire equipment {code} already exists")
        equipment_id = helpers.insert_audited(
            conn,
            actor,
            "fire_equipment",
            "fire.equipment_add",
            code=code,
            kind=kind,
            premises_id=premises_id,
            location_detail=location_detail,
            installed_on=installed.isoformat() if installed else None,
            service_due_on=service.isoformat() if service else None,
            check_interval_days=check_interval_days,
            note=note,
            audit_detail=code,
        )
        return equipment_detail(conn, equipment_id)


def retire_equipment(store: Store, actor: str, equipment_id: int, *, note: str) -> entries.Record:
    actor = helpers.require_actor(actor)
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        item = helpers.get_row(conn, "fire_equipment", equipment_id)
        if item["status"] == "retired":
            raise StateError(f"fire equipment {equipment_id} is already retired")
        helpers.update_fields(conn, "fire_equipment", equipment_id, status="retired", note=note)
        return audited(conn, actor, "fire.retire", "fire_equipment", equipment_id, equipment_detail)


list_equipment = listing.detail_lister(
    "fire_equipment|code, id|status:str? kind:str? as_of:object",
    equipment_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


def record_check(
    store: Store,
    actor: str,
    equipment_id: int,
    *,
    checked_by_staff_id: int,
    outcome: str,
    checked_on: object = None,
    fault_detail: str = "",
    remedied: bool = False,
    service_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, outcome, day, fault_detail = helpers.transition_inputs(
        actor, outcome, OUTCOMES, checked_on, fault_detail, "outcome/checked_on/fault_detail"
    )
    validation.require_not_future(day, "checked_on")
    note = validation.optional_text(note, "note")
    service = validation.optional_date(service_due_on, "service_due_on")
    if outcome == "pass" and fault_detail and not remedied:
        raise ValidationError("a passing check with a fault must record it remedied")
    if outcome == "fail" and not fault_detail:
        raise ValidationError("a failing check must name the fault")
    if outcome == "fail" and remedied:
        raise ValidationError("a remedied fault is a passing check, not a fail")
    helpers.require_order(service, day, "service_due_on cannot be before checked_on")
    with store.write() as conn:
        item = helpers.get_row(conn, "fire_equipment", equipment_id)
        if item["status"] == "retired":
            raise StateError(f"fire equipment {equipment_id} is retired")
        helpers.active_staff(conn, checked_by_staff_id)
        helpers.require_order(
            day, item["last_checked_on"], "checked_on cannot be before the last check"
        )
        check_id = helpers.insert_fields(
            conn,
            "fire_checks",
            equipment_id=equipment_id,
            checked_by_staff_id=checked_by_staff_id,
            checked_on=day.isoformat(),
            outcome=outcome,
            fault_detail=fault_detail,
            remedied=1 if remedied else 0,
            note=note,
        )
        status = "out_of_service" if outcome == "fail" else "in_service"
        conn.execute(
            "UPDATE fire_equipment SET status = ?, last_checked_on = ?,"
            " service_due_on = COALESCE(?, service_due_on), updated_at = ? WHERE id = ?",
            (
                status,
                day.isoformat(),
                service.isoformat() if service else None,
                helpers.now_iso(),
                equipment_id,
            ),
        )
        return audited(
            conn,
            actor,
            f"fire.check_{outcome}",
            "fire_checks",
            check_id,
            equipment_detail,
            "",
            as_of=day,
            detail_id=equipment_id,
        )


list_checks = listing.row_lister(
    "fire_checks|checked_on, id|equipment_id:int!",
    "id, equipment_id, checked_by_staff_id, checked_on, outcome, remedied",
    "parent_only:fire_equipment:equipment_id;eq:equipment_id",
)


def record_drill(
    store: Store,
    actor: str,
    *,
    conducted_by_staff_id: int,
    held_on: object = None,
    premises_id: int | None = None,
    evacuation_seconds: int = 0,
    participants: int = 0,
    outcome: str = "satisfactory",
    issues: str = "",
    follow_up_due_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, outcome, day = helpers.choice_day_inputs(
        actor, outcome, DRILL_OUTCOMES, held_on, "outcome/held_on"
    )
    validation.require_not_future(day, "held_on")
    evacuation_seconds = validation.require_int(evacuation_seconds, "evacuation_seconds", 0, 86400)
    participants = validation.require_int(participants, "participants", minimum=0, maximum=100000)
    issues = validation.optional_text(issues, "issues")
    note = validation.optional_text(note, "note")
    follow = validation.optional_date(follow_up_due_on, "follow_up_due_on")
    if outcome == "issues_found" and not issues:
        raise ValidationError("a drill with issues must describe them")
    if outcome == "issues_found" and follow is None:
        raise ValidationError("a drill with issues needs a follow-up due date")
    if outcome == "satisfactory" and issues:
        raise ValidationError("a satisfactory drill cannot list issues")
    helpers.require_order(follow, day, "follow_up_due_on cannot be before held_on")
    status = "open" if outcome == "issues_found" else "closed"
    with store.write() as conn:
        helpers.active_staff(conn, conducted_by_staff_id)
        helpers.check_ref(conn, "premises", premises_id)
        return helpers.insert_row(
            conn,
            actor,
            "fire_drills",
            "fire.drill",
            premises_id=premises_id,
            conducted_by_staff_id=conducted_by_staff_id,
            held_on=day.isoformat(),
            evacuation_seconds=evacuation_seconds,
            participants=participants,
            outcome=outcome,
            issues=issues,
            follow_up_due_on=follow.isoformat() if follow else None,
            status=status,
            closed_on=day.isoformat() if status == "closed" else None,
            closed_by_staff_id=conducted_by_staff_id if status == "closed" else None,
            note=note,
            audit_detail=outcome,
        )


def close_drill(
    store: Store,
    actor: str,
    drill_id: int,
    *,
    closed_by_staff_id: int,
    closed_on: object = None,
    note: str = "",
) -> entries.Record:
    actor = helpers.require_actor(actor)
    day = validation.require_not_future(
        validation.optional_date(closed_on, "closed_on") or date.today(), "closed_on"
    )
    note = validation.require_text(note, "note", max_len=500)
    with store.write() as conn:
        drill = helpers.get_row(conn, "fire_drills", drill_id)
        if drill["status"] == "closed":
            raise StateError(f"fire drill {drill_id} is already closed")
        helpers.active_staff(conn, closed_by_staff_id)
        helpers.require_order(day, drill["held_on"], "closed_on cannot be before held_on")
        helpers.update_fields(
            conn,
            "fire_drills",
            drill_id,
            status="closed",
            closed_on=day.isoformat(),
            closed_by_staff_id=closed_by_staff_id,
            note=note,
        )
        return audit_row(conn, actor, "fire.drill_close", "fire_drills", drill_id)


list_drills = listing.row_lister(
    "fire_drills|held_on DESC, id DESC|status:str? premises_id:int?",
    "id, premises_id, conducted_by_staff_id, held_on, evacuation_seconds, "
    "participants, outcome, follow_up_due_on, status, closed_on",
    ("choice:status;parent:premises_id:premises", DRILL_STATUSES),
)


def fire_report(
    store: Store, *, as_of: object = None, drill_interval_days: int = 182
) -> entries.Record:
    day = validation.optional_date(as_of, "as_of") or date.today()
    drill_interval_days = validation.require_int(
        drill_interval_days, "drill_interval_days", 1, 1095
    )
    items = list_equipment(store, as_of=day)
    rows = helpers.project_all(
        items,
        "equipment_id=id code kind premises_id status last_checked_on next_check_due_on "
        "check_overdue service_due_on service_overdue ready",
    )
    drills = list_drills(store)
    open_drills = [d for d in drills if d["status"] == "open"]
    follow_overdue = [
        d
        for d in open_drills
        if d["follow_up_due_on"] and str(d["follow_up_due_on"]) < day.isoformat()
    ]
    premises_rows = store.conn.execute(
        "SELECT id, name FROM premises WHERE active = 1 ORDER BY id"
    ).fetchall()
    drill_overdue: list[entries.Record] = []
    for premises in premises_rows:
        held = [d for d in drills if d["premises_id"] == premises["id"]]
        latest = max((str(d["held_on"]) for d in held), default=None)
        due = (
            (
                validation.parse_date(latest, "held_on") + timedelta(days=drill_interval_days)
            ).isoformat()
            if latest
            else None
        )
        if due is None or due < day.isoformat():
            drill_overdue.append(
                {
                    "premises_id": premises["id"],
                    "name": premises["name"],
                    "last_drill_on": latest,
                    "next_drill_due_on": due,
                }
            )
    evacuations = [int(d["evacuation_seconds"]) for d in drills if int(d["evacuation_seconds"])]
    return {
        "as_of": day.isoformat(),
        "equipment": rows,
        "check_overdue": [e for e in rows if e["check_overdue"]],
        "service_overdue": [e for e in rows if e["service_overdue"]],
        "out_of_service": [e for e in rows if e["status"] == "out_of_service"],
        "open_drills": open_drills,
        "drill_follow_up_overdue": follow_overdue,
        "premises_drill_overdue": drill_overdue,
        "totals": {
            "equipment": len(rows),
            "ready": sum(1 for e in rows if e["ready"]),
            "out_of_service": sum(1 for e in rows if e["status"] == "out_of_service"),
            **helpers.flag_totals(rows, "check_overdue service_overdue"),
            "drills": len(drills),
            "open_drills": len(open_drills),
            "average_evacuation_seconds": (
                round(sum(evacuations) / len(evacuations), 1) if evacuations else None
            ),
        },
    }
