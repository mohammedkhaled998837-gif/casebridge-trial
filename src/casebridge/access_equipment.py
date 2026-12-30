"""Access equipment: ladders, steps and towers with inspections.

Operations only. Each item states its inspection interval; the next
inspection due date is derived from the last inspection, never typed
in. A failed inspection quarantines the equipment until a passing
inspection with the defect remedied returns it to service, and
equipment past its inspection interval is named in the report rather
than assumed safe. Location detail never appears in reports.
"""

from datetime import date, timedelta

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = ("ladder", "step_ladder", "tower", "platform", "other")
STATUSES = ("in_service", "quarantined", "retired")
OUTCOMES = validation.PASS_FAIL


def _equipment_flags(
    conn: entries.Conn, equipment: entries.Record, day: date, equipment_id: int
) -> None:
    entries.derive_due(
        equipment,
        day,
        "last_inspected_on inspection_interval_days next_inspection_due_on inspection_overdue",
    )
    equipment["inspections"] = helpers.child_count(
        conn, "access_inspections|equipment_id", equipment_id
    )


equipment_detail = listing.detail_maker(
    "access_equipment", _equipment_flags, id_name="equipment_id"
)


def add_equipment(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "ladder",
    premises_id: int | None = None,
    location_detail: str = "",
    inspection_interval_days: int = 90,
    last_inspected_on: object = None,
    note: str = "",
) -> entries.Record:
    actor, code = helpers.actor_code(actor, code)
    kind, inspection_interval_days = helpers.choice_int(
        kind, "kind", KINDS, inspection_interval_days, "inspection_interval_days", 1, 1095
    )
    location_detail, note = helpers.optional_pair(
        location_detail, "location_detail", note, "note", first_max=300
    )
    inspected_day = validation.optional_date(last_inspected_on, "last_inspected_on")
    if inspected_day is not None:
        validation.require_not_future(inspected_day, "last_inspected_on")
    inspected = inspected_day.isoformat() if inspected_day is not None else None
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if helpers.first_row(conn, "SELECT id FROM access_equipment WHERE code = ?", (code,)):
            raise RuleError(f"access equipment {code} already exists")
        equipment_id = helpers.insert_audited(
            conn,
            actor,
            "access_equipment",
            "access.equipment_add",
            code=code,
            kind=kind,
            premises_id=premises_id,
            location_detail=location_detail,
            inspection_interval_days=inspection_interval_days,
            last_inspected_on=inspected,
            note=note,
            audit_detail=code,
        )
        return equipment_detail(conn, equipment_id)


def record_inspection(
    store: Store,
    actor: str,
    equipment_id: int,
    *,
    inspected_by_staff_id: int,
    outcome: str,
    inspected_on: object = None,
    defect_detail: str = "",
    remedied: bool = False,
    note: str = "",
) -> entries.Record:
    actor, outcome, day, defect_detail = helpers.transition_inputs(
        actor,
        outcome,
        OUTCOMES,
        inspected_on,
        defect_detail,
        "outcome/inspected_on/defect_detail:500",
    )
    validation.require_not_future(day, "inspected_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        equipment = helpers.get_row(conn, "access_equipment", equipment_id)
        helpers.require_status(
            equipment, "!retired", StateError, f"access equipment {equipment_id} is retired"
        )
        helpers.active_staff(conn, inspected_by_staff_id)
        if equipment["last_inspected_on"] and day.isoformat() < helpers.row_text(
            equipment, "last_inspected_on"
        ):
            raise ValidationError("inspected_on cannot be before the last inspection")
        if outcome == "fail" and not defect_detail:
            raise ValidationError("a failed inspection must name the defect")
        if outcome == "pass" and defect_detail and not remedied:
            raise ValidationError("a passing inspection with a defect must record it remedied")
        inspection_id = helpers.insert_fields(
            conn,
            "access_inspections",
            equipment_id=equipment_id,
            inspected_by_staff_id=inspected_by_staff_id,
            inspected_on=day.isoformat(),
            outcome=outcome,
            defect_detail=defect_detail,
            remedied=int(remedied),
            note=note,
        )
        status = "in_service" if outcome == "pass" else "quarantined"
        helpers.update_fields(
            conn, "access_equipment", equipment_id, status=status, last_inspected_on=day.isoformat()
        )
        helpers.audit(
            conn, actor, "access.inspection", "access_inspections", inspection_id, outcome
        )
        result = helpers.row_dict(helpers.get_row(conn, "access_inspections", inspection_id))
        result["equipment_status"] = status
        return result


def retire_equipment(store: Store, actor: str, equipment_id: int, *, note: str) -> entries.Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        equipment = helpers.get_row(conn, "access_equipment", equipment_id)
        helpers.require_status(
            equipment, "!retired", StateError, f"access equipment {equipment_id} is already retired"
        )
        helpers.update_fields(conn, "access_equipment", equipment_id, status="retired", note=note)
        return audited(
            conn, actor, "access.retire", "access_equipment", equipment_id, equipment_detail
        )


list_equipment = listing.detail_lister(
    "access_equipment|code, id|status:str? kind:str? as_of:object",
    equipment_detail,
    ("choice:status;choice:kind;day", STATUSES, KINDS),
)


list_inspections = listing.row_lister(
    "access_inspections|inspected_on, id|equipment_id:int!",
    "id, equipment_id, inspected_by_staff_id, inspected_on, outcome, remedied",
    "parent_only:access_equipment:equipment_id;eq:equipment_id",
)


def access_report(
    store: Store, *, as_of: object = None, due_within_days: int = 14
) -> entries.Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.optional_date(as_of, "as_of") or date.today()
    equipment = list_equipment(store, as_of=day)
    rows = helpers.project_all(
        equipment,
        "equipment_id=id code kind status last_inspected_on next_inspection_due_on "
        "inspection_overdue",
    )
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    by_kind = helpers.group_entries(rows, "kind", where=("status", "in_service"))
    return {
        "as_of": day.isoformat(),
        "equipment": rows,
        "overdue": helpers.flagged(rows, "inspection_overdue"),
        "quarantined": helpers.matching(rows, "status", "quarantined"),
        "due_soon": [
            e
            for e in rows
            if e["status"] != "retired"
            and e["next_inspection_due_on"] is not None
            and day.isoformat() <= helpers.row_text(e, "next_inspection_due_on") <= horizon
        ],
        "never_inspected": helpers.select(rows, "status!=retired last_inspected_on=~"),
        "in_service_by_kind": by_kind,
        "totals": {
            "equipment": len(rows),
            **helpers.field_totals(rows, "status", "in_service quarantined"),
            "inspection_overdue": helpers.count(rows, "inspection_overdue"),
        },
    }
