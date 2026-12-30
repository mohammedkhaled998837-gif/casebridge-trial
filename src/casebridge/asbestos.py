"""Asbestos register: materials, condition inspections and removal.

Operations only. Each material states its inspection interval; the
next inspection due date is derived from the last inspection, never
typed in. Damaged or poor material cannot be inspected and left
silent: the inspection must require an action and name it, and the
material stays action-required until a remedied inspection finds it
sound or it is removed with a recorded detail. Location and removal
detail never appear in reports.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Counts, Record, derive_due
from .errors import RuleError, StateError, ValidationError
from .store import Store

KINDS = tuple(
    "ceiling_tile pipe_lagging floor_tile roof_sheet textured_coating board other".split()
)
CONDITIONS = ("good", "fair", "poor", "damaged")
STATUSES = ("in_situ", "action_required", "encapsulated", "removed")
UNSOUND = ("poor", "damaged")


def _material_flags(conn: Conn, material: Record, day: date, material_id: int) -> None:
    derive_due(
        material,
        day,
        "last_inspected_on inspection_interval_days next_inspection_due_on inspection_overdue",
        terminal="removed",
    )
    material["inspections"] = helpers.child_count(
        conn, "asbestos_inspections|material_id", material_id
    )


material_detail = listing.detail_maker("asbestos_materials", _material_flags, id_name="material_id")


def add_material(
    store: Store,
    actor: str,
    *,
    code: str,
    kind: str = "ceiling_tile",
    premises_id: int | None = None,
    location_detail: str = "",
    condition: str = "good",
    inspection_interval_days: int = 365,
    last_inspected_on: object = None,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    kind = validation.require_choice(kind, "kind", KINDS)
    condition, inspection_interval_days = helpers.choice_int(
        condition,
        "condition",
        CONDITIONS,
        inspection_interval_days,
        "inspection_interval_days",
        1,
        1095,
    )
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    inspected = (
        validation.require_not_future(
            validation.parse_date(last_inspected_on, "last_inspected_on"), "last_inspected_on"
        ).isoformat()
        if last_inspected_on is not None
        else None
    )
    status = "action_required" if condition in UNSOUND else "in_situ"
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM asbestos_materials WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"asbestos material {code} already exists")
        material_id = helpers.insert_audited(
            conn,
            actor,
            "asbestos_materials",
            "asbestos.material_add",
            code=code,
            kind=kind,
            premises_id=premises_id,
            location_detail=location_detail,
            condition=condition,
            status=status,
            inspection_interval_days=inspection_interval_days,
            last_inspected_on=inspected,
            note=note,
            audit_detail=code,
        )
        return material_detail(conn, material_id)


def record_inspection(
    store: Store,
    actor: str,
    material_id: int,
    *,
    inspected_by_staff_id: int,
    condition_found: str,
    inspected_on: object = None,
    action_required: bool = False,
    action_detail: str = "",
    remedied: bool = False,
    note: str = "",
) -> Record:
    actor, condition_found, day, action_detail = helpers.transition_inputs(
        actor,
        condition_found,
        CONDITIONS,
        inspected_on,
        action_detail,
        "condition_found/inspected_on/action_detail:500",
    )
    validation.require_not_future(day, "inspected_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        material = helpers.get_row(conn, "asbestos_materials", material_id)
        helpers.require_status(
            material, "!removed", StateError, f"asbestos material {material_id} has been removed"
        )
        helpers.active_staff(conn, inspected_by_staff_id)
        helpers.require_order(
            day, material["last_inspected_on"], "inspected_on cannot be before the last inspection"
        )
        if condition_found in UNSOUND and not action_required:
            raise ValidationError("poor or damaged material must require an action")
        if action_required and not action_detail:
            raise ValidationError("a required action must be named")
        if remedied and condition_found in UNSOUND:
            raise ValidationError("remedied material cannot still be poor or damaged")
        if remedied and action_required:
            raise ValidationError("remedied material cannot still require an action")
        inspection_id = helpers.insert_fields(
            conn,
            "asbestos_inspections",
            material_id=material_id,
            inspected_by_staff_id=inspected_by_staff_id,
            inspected_on=day,
            condition_found=condition_found,
            action_required=int(action_required),
            action_detail=action_detail,
            remedied=int(remedied),
            note=note,
        )
        if action_required:
            status = "action_required"
        elif material["status"] == "action_required" and not remedied:
            status = "action_required"
        elif material["status"] == "encapsulated":
            status = "encapsulated"
        else:
            status = "in_situ"
        helpers.update_fields(
            conn,
            "asbestos_materials",
            material_id,
            condition=condition_found,
            status=status,
            last_inspected_on=day,
        )
        helpers.audit(
            conn, actor, "asbestos.inspection", "asbestos_inspections", inspection_id, status
        )
        result = helpers.row_dict(helpers.get_row(conn, "asbestos_inspections", inspection_id))
        result["material_status"] = status
        return result


def encapsulate_material(store: Store, actor: str, material_id: int, *, note: str) -> Record:
    actor, note = helpers.actor_text(actor, note, "note", 500)
    with store.write() as conn:
        material = helpers.get_row(conn, "asbestos_materials", material_id)
        helpers.require_status(
            material, "!removed", StateError, f"asbestos material {material_id} has been removed"
        )
        helpers.require_status(
            material,
            "!encapsulated",
            StateError,
            f"asbestos material {material_id} is already encapsulated",
        )
        if material["condition"] == "damaged":
            raise StateError("damaged material must be remedied or removed, not encapsulated")
        helpers.update_fields(
            conn, "asbestos_materials", material_id, status="encapsulated", note=note
        )
        return audited(
            conn, actor, "asbestos.encapsulate", "asbestos_materials", material_id, material_detail
        )


def remove_material(
    store: Store,
    actor: str,
    material_id: int,
    *,
    removal_detail: str,
    removed_on: object = None,
    note: str = "",
) -> Record:
    actor, removal_detail = helpers.actor_text(actor, removal_detail, "removal_detail", 500)
    note = validation.optional_text(note, "note")
    day = validation.require_not_future(
        validation.optional_date(removed_on, "removed_on") or date.today(), "removed_on"
    )
    with store.write() as conn:
        material = helpers.get_row(conn, "asbestos_materials", material_id)
        helpers.require_status(
            material, "!removed", StateError, f"asbestos material {material_id} is already removed"
        )
        helpers.require_order(
            day, material["last_inspected_on"], "removed_on cannot be before the last inspection"
        )
        conn.execute(
            "UPDATE asbestos_materials SET status = 'removed', removed_on = ?,"
            " removal_detail = ?, note = ?, updated_at = ? WHERE id = ?",
            (day.isoformat(), removal_detail, note, helpers.now_iso(), material_id),
        )
        return audited(
            conn, actor, "asbestos.remove", "asbestos_materials", material_id, material_detail
        )


list_materials = listing.detail_lister(
    "asbestos_materials|code, id|status:str? kind:str? condition:str? as_of:object",
    material_detail,
    ("choice:status;choice:kind;choice:condition;day", STATUSES, KINDS, CONDITIONS),
)


list_inspections = listing.row_lister(
    "asbestos_inspections|inspected_on, id|material_id:int!",
    "id, material_id, inspected_by_staff_id, "
    "inspected_on, condition_found, action_required, remedied",
    "parent_only:asbestos_materials:material_id;eq:material_id",
)


def asbestos_report(store: Store, *, as_of: object = None, due_within_days: int = 30) -> Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.optional_date(as_of, "as_of") or date.today()
    entries = [
        helpers.project(
            m,
            "material_id=id code kind condition status last_inspected_on "
            "next_inspection_due_on inspection_overdue",
        )
        for m in list_materials(store, as_of=day)
    ]
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    by_condition: Counts = {}
    for entry in entries:
        if entry["status"] != "removed":
            key = helpers.row_text(entry, "condition")
            by_condition[key] = by_condition.get(key, 0) + 1
    return helpers.report_dict(
        day,
        materials=entries,
        action_required=[e for e in entries if e["status"] == "action_required"],
        damaged=[e for e in entries if e["condition"] == "damaged" and e["status"] != "removed"],
        overdue=helpers.flagged(entries, "inspection_overdue"),
        due_soon=[
            e
            for e in entries
            if e["status"] != "removed"
            and e["next_inspection_due_on"] is not None
            and day.isoformat() <= helpers.row_text(e, "next_inspection_due_on") <= horizon
        ],
        never_inspected=[
            e for e in entries if e["status"] != "removed" and e["last_inspected_on"] is None
        ],
        in_situ_by_condition=by_condition,
        totals={
            "materials": len(entries),
            **helpers.field_totals(entries, "status", "action_required removed"),
            "inspection_overdue": sum(1 for e in entries if e["inspection_overdue"]),
        },
    )
