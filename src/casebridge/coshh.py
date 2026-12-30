"""COSHH chemicals: stock, expiry and control assessments.

Operations only. Each chemical states its hazard class, container
stock, expiry and assessment interval; the next assessment due date
is derived, never typed in. Stock only moves through recorded moves
and can never go negative. An assessment that finds controls missing
must name the action and quarantines the chemical until a later
assessment finds controls in place; expired stock cannot be assessed
satisfactory or drawn on. Storage and disposal detail never appear
in reports.
"""

from datetime import date, timedelta

from . import helpers, listing, validation
from .entries import Conn, Record, count, iso_or_none, select, total
from .errors import RuleError, StateError, ValidationError
from .store import Store

HAZARD_CLASSES = tuple("irritant corrosive flammable toxic environmental oxidising other".split())
STATUSES = ("in_use", "quarantined", "disposed")
EXPOSURE_ROUTES = ("skin", "inhalation", "eyes", "ingestion", "injection")
OUTCOMES = ("satisfactory", "action_required")


def _chemical_flags(conn: Conn, chemical: Record, day: date, chemical_id: int) -> None:
    last = chemical["last_assessed_on"]
    due = (
        date.fromisoformat(str(last)) + timedelta(days=int(chemical["assessment_interval_days"]))
        if last
        else None
    )
    chemical["next_assessment_due_on"] = iso_or_none(due)
    chemical["assessment_overdue"] = bool(
        chemical["status"] != "disposed" and (due is None or due < day)
    )
    expires = chemical["expires_on"]
    chemical["expired"] = bool(
        chemical["status"] != "disposed" and expires and date.fromisoformat(str(expires)) < day
    )
    chemical["assessments"] = helpers.row_count(
        conn, "chemical_assessments WHERE chemical_id = ?", (chemical_id,)
    )


chemical_detail = listing.detail_maker("chemicals", _chemical_flags, id_name="chemical_id")


def add_chemical(
    store: Store,
    actor: str,
    *,
    code: str,
    product_name: str = "",
    hazard_class: str = "irritant",
    premises_id: int | None = None,
    storage_detail: str = "",
    containers: int = 0,
    expires_on: object = None,
    assessment_interval_days: int = 365,
    last_assessed_on: object = None,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    product_name = validation.optional_text(product_name, "product_name", max_len=200)
    hazard_class = validation.require_choice(hazard_class, "hazard_class", HAZARD_CLASSES)
    containers = validation.require_int(containers, "containers", minimum=0, maximum=100000)
    assessment_interval_days, storage_detail = helpers.int_note(
        assessment_interval_days,
        "assessment_interval_days",
        1,
        1095,
        storage_detail,
        "storage_detail",
        note_max_len=300,
    )
    note = validation.optional_text(note, "note")
    expires = validation.optional_iso(expires_on, "expires_on")
    assessed_day = validation.optional_date(last_assessed_on, "last_assessed_on")
    if assessed_day is not None:
        validation.require_not_future(assessed_day, "last_assessed_on")
    assessed = assessed_day.isoformat() if assessed_day is not None else None
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        helpers.require_unique_code(conn, "chemicals", code, "chemical")
        chemical_id = helpers.insert_audited(
            conn,
            actor,
            "chemicals",
            "coshh.chemical_add",
            "code product_name hazard_class premises_id storage_detail containers "
            "expires_on assessment_interval_days last_assessed_on note",
            (
                code,
                product_name,
                hazard_class,
                premises_id,
                storage_detail,
                containers,
                expires,
                assessment_interval_days,
                assessed,
                note,
            ),
            audit_detail=code,
        )
        return chemical_detail(conn, chemical_id)


def record_assessment(
    store: Store,
    actor: str,
    chemical_id: int,
    *,
    assessed_by_staff_id: int,
    controls_in_place: bool,
    assessed_on: object = None,
    exposure_route: str = "skin",
    action_detail: str = "",
    note: str = "",
) -> Record:
    actor, exposure_route, day, action_detail = helpers.transition_inputs(
        actor,
        exposure_route,
        EXPOSURE_ROUTES,
        assessed_on,
        action_detail,
        "exposure_route/assessed_on/action_detail:500",
    )
    validation.require_not_future(day, "assessed_on")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        chemical = helpers.get_row(conn, "chemicals", chemical_id)
        if chemical["status"] == "disposed":
            raise StateError(f"chemical {chemical_id} has been disposed of")
        helpers.active_staff(conn, assessed_by_staff_id)
        if chemical["last_assessed_on"] and day.isoformat() < str(chemical["last_assessed_on"]):
            raise ValidationError("assessed_on cannot be before the last assessment")
        expired = bool(
            chemical["expires_on"] and date.fromisoformat(str(chemical["expires_on"])) < day
        )
        if expired and controls_in_place:
            raise ValidationError("expired stock cannot be assessed satisfactory")
        outcome = "satisfactory" if controls_in_place else "action_required"
        if outcome == "action_required" and not action_detail:
            raise ValidationError("missing controls must name the action")
        status = "in_use" if controls_in_place else "quarantined"
        result = helpers.insert_row(
            conn,
            actor,
            "chemical_assessments",
            "coshh.assessment",
            "chemical_id assessed_by_staff_id assessed_on exposure_route "
            "controls_in_place outcome action_detail note",
            (
                chemical_id,
                assessed_by_staff_id,
                day.isoformat(),
                exposure_route,
                1 if controls_in_place else 0,
                outcome,
                action_detail,
                note,
            ),
            audit_detail=outcome,
        )
        conn.execute(
            "UPDATE chemicals SET status = ?, last_assessed_on = ?, updated_at = ? WHERE id = ?",
            (status, day.isoformat(), result["created_at"], chemical_id),
        )
        result["chemical_status"] = status
        return result


def move_stock(
    store: Store,
    actor: str,
    chemical_id: int,
    *,
    moved_by_staff_id: int,
    delta_containers: int,
    moved_on: object = None,
    reason: str = "",
    note: str = "",
) -> Record:
    actor, delta_containers = helpers.actor_int(
        actor, delta_containers, "delta_containers", -100000, 100000
    )
    if delta_containers == 0:
        raise ValidationError("delta_containers cannot be zero")
    day = validation.parse_date(moved_on, "moved_on") if moved_on is not None else date.today()
    validation.require_not_future(day, "moved_on")
    reason = validation.require_text(reason, "reason")
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        chemical = helpers.get_row(conn, "chemicals", chemical_id)
        if chemical["status"] == "disposed":
            raise StateError(f"chemical {chemical_id} has been disposed of")
        helpers.active_staff(conn, moved_by_staff_id)
        if delta_containers < 0 and chemical["status"] == "quarantined":
            raise StateError("quarantined stock cannot be drawn on")
        if (
            delta_containers < 0
            and chemical["expires_on"]
            and date.fromisoformat(str(chemical["expires_on"])) < day
        ):
            raise StateError("expired stock cannot be drawn on")
        new_total = int(chemical["containers"]) + delta_containers
        if new_total < 0:
            raise RuleError("chemical stock cannot go negative")
        result = helpers.insert_row(
            conn,
            actor,
            "chemical_stock_moves",
            "coshh.stock_move",
            "chemical_id moved_by_staff_id moved_on delta_containers reason note",
            (chemical_id, moved_by_staff_id, day.isoformat(), delta_containers, reason, note),
            audit_detail=str(delta_containers),
        )
        conn.execute(
            "UPDATE chemicals SET containers = ?, updated_at = ? WHERE id = ?",
            (new_total, result["created_at"], chemical_id),
        )
        result["containers"] = new_total
        return result


def dispose_chemical(
    store: Store,
    actor: str,
    chemical_id: int,
    *,
    disposal_detail: str,
    disposed_on: object = None,
    note: str = "",
) -> Record:
    actor, disposal_detail = helpers.actor_text(actor, disposal_detail, "disposal_detail", 500)
    note = validation.optional_text(note, "note")
    day = (
        validation.parse_date(disposed_on, "disposed_on")
        if disposed_on is not None
        else date.today()
    )
    validation.require_not_future(day, "disposed_on")
    with store.write() as conn:
        chemical = helpers.get_row(conn, "chemicals", chemical_id)
        if chemical["status"] == "disposed":
            raise StateError(f"chemical {chemical_id} is already disposed of")
        helpers.update_audited(
            conn,
            actor,
            "chemicals",
            chemical_id,
            "coshh.dispose",
            "status containers disposed_on disposal_detail note",
            ("disposed", 0, day.isoformat(), disposal_detail, note),
        )
        return chemical_detail(conn, chemical_id)


list_chemicals = listing.detail_lister(
    "chemicals|code, id|status:str? hazard_class:str? as_of:object",
    chemical_detail,
    ("choice:status;choice:hazard_class;day", STATUSES, HAZARD_CLASSES),
)


list_assessments = listing.row_lister(
    "chemical_assessments|assessed_on, id|chemical_id:int!",
    "id, chemical_id, assessed_by_staff_id, "
    "assessed_on, exposure_route, controls_in_place, outcome",
    "parent_only:chemicals:chemical_id;eq:chemical_id",
)


list_stock_moves = listing.row_lister(
    "chemical_stock_moves|moved_on, id|chemical_id:int!",
    "id, chemical_id, moved_by_staff_id, moved_on, delta_containers, reason",
    "parent_only:chemicals:chemical_id;eq:chemical_id",
)


def coshh_report(store: Store, *, as_of: object = None, due_within_days: int = 30) -> Record:
    due_within_days = validation.require_int(
        due_within_days, "due_within_days", minimum=0, maximum=365
    )
    day = validation.parse_date(as_of, "as_of") if as_of is not None else date.today()
    entries = [
        helpers.project(
            c,
            "chemical_id=id code hazard_class status containers expires_on expired "
            "last_assessed_on next_assessment_due_on assessment_overdue",
        )
        for c in list_chemicals(store, as_of=day)
    ]
    horizon = (day + timedelta(days=due_within_days)).isoformat()
    by_hazard = helpers.group_entries(entries, "hazard_class", where=("status", "in_use"))
    return {
        "as_of": day.isoformat(),
        "chemicals": entries,
        "quarantined": select(entries, "status=quarantined"),
        "expired": helpers.flagged(entries, "expired"),
        "expiring_soon": [
            e
            for e in entries
            if e["status"] != "disposed"
            and e["expires_on"] is not None
            and day.isoformat() <= str(e["expires_on"]) <= horizon
        ],
        "assessment_overdue": helpers.flagged(entries, "assessment_overdue"),
        "never_assessed": select(entries, "status!=disposed last_assessed_on=~"),
        "out_of_stock": [
            e for e in entries if e["status"] == "in_use" and int(e["containers"]) == 0
        ],
        "in_use_by_hazard_class": by_hazard,
        "totals": {
            "chemicals": len(entries),
            "quarantined": count(entries, "status=quarantined"),
            **helpers.flag_totals(entries, "expired assessment_overdue"),
            "containers": total(entries, "containers", "status!=disposed"),
        },
    }
