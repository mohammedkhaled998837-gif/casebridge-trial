"""Winter gritting: salt stores and runs that draw stock down.

Operations only. A store states its capacity and minimum level; stock
can never go negative or over capacity. A gritting run records the
forecast minimum temperature and salt used, deducting stock in the
same transaction, and is refused when the store cannot cover it.
Location and area detail never appear in reports.
"""

from datetime import date

from . import helpers, listing, validation
from .audit_tail import audited
from .entries import Conn, Record, select, total
from .errors import RuleError, StateError, ValidationError
from .store import Store

STATUSES = ("in_use", "closed")


def store_detail(conn: Conn, store_id: int) -> Record:
    entry = helpers.row_dict(helpers.get_row(conn, "salt_stores", store_id))
    entry["below_minimum"] = bool(
        entry["status"] == "in_use" and int(entry["stock_kg"]) < int(entry["minimum_kg"])
    )
    entry["headroom_kg"] = int(entry["capacity_kg"]) - int(entry["stock_kg"])
    entry["runs"] = helpers.row_count(conn, "gritting_runs WHERE store_id = ?", (store_id,))
    return entry


def add_store(
    store: Store,
    actor: str,
    *,
    code: str,
    premises_id: int | None = None,
    location_detail: str = "",
    capacity_kg: int = 500,
    stock_kg: int = 0,
    minimum_kg: int = 100,
    note: str = "",
) -> Record:
    actor, code = helpers.actor_code(actor, code)
    capacity_kg = validation.require_int(capacity_kg, "capacity_kg", minimum=1, maximum=100000)
    stock_kg = validation.require_int(stock_kg, "stock_kg", minimum=0, maximum=100000)
    minimum_kg = validation.require_int(minimum_kg, "minimum_kg", minimum=0, maximum=100000)
    if stock_kg > capacity_kg:
        raise ValidationError("stock_kg cannot exceed capacity_kg")
    if minimum_kg > capacity_kg:
        raise ValidationError("minimum_kg cannot exceed capacity_kg")
    location_detail = validation.optional_text(location_detail, "location_detail", max_len=300)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.check_ref(conn, "premises", premises_id)
        if conn.execute("SELECT id FROM salt_stores WHERE code = ?", (code,)).fetchone():
            raise RuleError(f"salt store {code} already exists")
        store_id = helpers.insert_audited(
            conn,
            actor,
            "salt_stores",
            "salt_store.add",
            code=code,
            premises_id=premises_id,
            location_detail=location_detail,
            capacity_kg=capacity_kg,
            stock_kg=stock_kg,
            minimum_kg=minimum_kg,
            note=note,
            audit_detail=code,
        )
        return store_detail(conn, store_id)


def restock(store: Store, actor: str, store_id: int, *, kg: int, note: str = "") -> Record:
    actor, kg = helpers.actor_int(actor, kg, "kg", 1, 100000)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        entry = helpers.get_row(conn, "salt_stores", store_id)
        if entry["status"] != "in_use":
            raise StateError(f"salt store {store_id} is {entry['status']}; cannot restock")
        if int(entry["stock_kg"]) + kg > int(entry["capacity_kg"]):
            raise ValidationError("restock would exceed capacity_kg")
        conn.execute(
            "UPDATE salt_stores SET stock_kg = stock_kg + ?, note = ?, updated_at = ? WHERE id = ?",
            (kg, note, helpers.now_iso(), store_id),
        )
        return audited(
            conn, actor, "salt_store.restock", "salt_stores", store_id, store_detail, str(kg)
        )


def record_run(
    store: Store,
    actor: str,
    store_id: int,
    *,
    run_by_staff_id: int,
    salt_used_kg: int,
    gritting_threshold_c_x10: int,
    forecast_min_c_x10: int = 0,
    run_on: object = None,
    areas_detail: str = "",
    incident_reported: bool = False,
    note: str = "",
) -> Record:
    actor, salt_used_kg = helpers.actor_int(actor, salt_used_kg, "salt_used_kg", 1, 100000)
    forecast_min_c_x10 = validation.require_int(forecast_min_c_x10, "forecast_min_c_x10", -300, 300)
    gritting_threshold_c_x10 = validation.require_int(
        gritting_threshold_c_x10, "gritting_threshold_c_x10", -300, 300
    )
    day = (
        validation.require_not_future(validation.parse_date(run_on, "run_on"), "run_on")
        if run_on is not None
        else date.today()
    )
    areas_detail = validation.optional_text(areas_detail, "areas_detail", max_len=500)
    note = validation.optional_text(note, "note")
    with store.write() as conn:
        helpers.active_staff(conn, run_by_staff_id)
        entry = helpers.get_row(conn, "salt_stores", store_id)
        if entry["status"] != "in_use":
            raise StateError(f"salt store {store_id} is {entry['status']}; cannot grit")
        if salt_used_kg > int(entry["stock_kg"]):
            raise StateError(f"run needs {salt_used_kg}kg but only {entry['stock_kg']}kg in store")
        run_id = helpers.insert_fields(
            conn,
            "gritting_runs",
            store_id=store_id,
            run_by_staff_id=run_by_staff_id,
            run_on=day.isoformat(),
            forecast_min_c_x10=forecast_min_c_x10,
            salt_used_kg=salt_used_kg,
            areas_detail=areas_detail,
            incident_reported=int(incident_reported),
            note=note,
        )
        conn.execute(
            "UPDATE salt_stores SET stock_kg = stock_kg - ?, updated_at = ? WHERE id = ?",
            (salt_used_kg, helpers.now_iso(), store_id),
        )
        helpers.audit(
            conn, actor, "gritting_run.record", "gritting_runs", run_id, str(salt_used_kg)
        )
        detail = store_detail(conn, store_id)
        detail["run_id"] = run_id
        detail["forecast_min_c"] = forecast_min_c_x10 / 10
        detail["gritting_threshold_c"] = gritting_threshold_c_x10 / 10
        detail["gritting_expected"] = forecast_min_c_x10 <= gritting_threshold_c_x10
        return detail


close_store = listing.retire_maker(
    "salt_stores",
    store_detail,
    "salt store {} already closed",
    "salt_store.close",
    name="close_store",
    id_name="store_id",
    status="closed",
)


list_stores = listing.detail_lister(
    "salt_stores|code|status:str?", store_detail, ("choice:status", STATUSES)
)


list_runs = listing.row_lister(
    "gritting_runs|run_on, id|store_id:int!",
    "id, store_id, run_by_staff_id, run_on, "
    "forecast_min_c_x10, salt_used_kg, incident_reported, created_at, updated_at",
    "parent_only:salt_stores:store_id;eq:store_id",
)


def _gritting_report_body(store: Store, day: date) -> Record:
    entries = [
        helpers.project(
            s, "store_id=id code status stock_kg minimum_kg capacity_kg below_minimum runs"
        )
        for s in list_stores(store)
    ]
    incidents = helpers.row_count(store.conn, "gritting_runs WHERE incident_reported = 1")
    return {
        "as_of": day.isoformat(),
        "stores": entries,
        "below_minimum": select(entries, "below_minimum"),
        "empty": select(entries, "status=in_use stock_kg=0"),
        "total_stock_kg": total(entries, "stock_kg", "status=in_use"),
        "incidents_reported": incidents,
    }


gritting_report = listing.report_maker(_gritting_report_body)
