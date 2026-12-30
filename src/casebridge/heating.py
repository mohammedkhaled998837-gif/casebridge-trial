"""Heating plant: boilers, service due dates and judged checks.

Operations only. Each boiler states its service interval; the next
service due date derives from the last recorded service. A check
judges flow temperature and system pressure against stated bands:
an unsafe reading isolates the boiler until a later check is safe,
and a caution reading is reported without isolating. Location and
action detail never appear in reports.
"""

from . import helpers, validation
from .entries import Counts, OptRecord, Record, Row
from .equipment_engine import LifecycleHooks, bind
from .equipment_specs_lifts_boilers import SPECS
from .errors import StateError
from .store import Store

FUELS = ("gas", "oil", "electric", "heat_pump")
STATUSES = SPECS[1].statuses
# Stated bands: flow temperature in Celsius, pressure in bar x10.
FLOW_SAFE_MAX_C = 82
FLOW_CAUTION_MAX_C = 75
PRESSURE_SAFE_MIN_X10 = 10
PRESSURE_SAFE_MAX_X10 = 25
PRESSURE_CAUTION_MIN_X10 = 12
PRESSURE_CAUTION_MAX_X10 = 22


def verdict_for(flow_temp_c: int, pressure_bar_x10: int) -> str:
    if flow_temp_c > FLOW_SAFE_MAX_C or not (
        PRESSURE_SAFE_MIN_X10 <= pressure_bar_x10 <= PRESSURE_SAFE_MAX_X10
    ):
        return "unsafe"
    if flow_temp_c > FLOW_CAUTION_MAX_C or not (
        PRESSURE_CAUTION_MIN_X10 <= pressure_bar_x10 <= PRESSURE_CAUTION_MAX_X10
    ):
        return "caution"
    return "safe"


def _verdict(values: Counts, flags: dict[str, bool]) -> str:
    return verdict_for(values["flow_temp_c"], values["pressure_bar_x10"])


def _derived_latest(item: Record, latest: OptRecord) -> None:
    item["latest_verdict"] = (
        verdict_for(int(latest["flow_temp_c"]), int(latest["pressure_bar_x10"])) if latest else None
    )
    item["latest_checked_on"] = latest["checked_on"] if latest else None


def _sound(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> bool:
    return outcome != "unsafe"


def _record_extra(item: Record, values: Counts, flags: dict[str, bool], outcome: str) -> None:
    item["verdict"] = outcome
    item["pressure_bar"] = values["pressure_bar_x10"] / 10


def _event_extra(event: Record, register: Row) -> None:
    event["verdict"] = verdict_for(int(event["flow_temp_c"]), int(event["pressure_bar_x10"]))
    event["pressure_bar"] = int(event["pressure_bar_x10"]) / 10


(
    boiler_detail,
    add_boiler,
    record_check,
    decommission_boiler,
    list_boilers,
    list_checks,
    heating_report,
) = bind(
    SPECS[1],
    LifecycleHooks(
        verdict=lambda values, flags, row: _verdict(values, flags),
        detail_required=lambda values, flags, outcome: outcome == "unsafe",
        detail_required_message="an unsafe check requires an action record",
        derived_latest=_derived_latest,
        sound=_sound,
        record_extra=_record_extra,
        event_extra=_event_extra,
        entry_keys=tuple(
            "boiler_id code fuel status last_service_on next_service_due_on "
            "service_overdue latest_verdict latest_checked_on checks".split()
        ),
        buckets=(
            (
                "caution",
                lambda entry: entry["latest_verdict"] == "caution" and entry["status"] == "in_use",
            ),
        ),
    ),
)


def record_service(
    store: Store, actor: str, boiler_id: int, *, serviced_on: object = None, note: str = ""
) -> Record:
    actor, day, note = helpers.actor_day_note(actor, serviced_on, "serviced_on", note)
    validation.require_not_future(day, "serviced_on")
    with store.write() as conn:
        boiler = helpers.get_row(conn, "boilers", boiler_id)
        if boiler["status"] == "decommissioned":
            raise StateError(f"boiler {boiler_id} is decommissioned; cannot service")
        helpers.require_order(
            day, boiler["last_service_on"], "serviced_on cannot be before the last service"
        )
        helpers.update_audited(
            conn,
            actor,
            "boilers",
            boiler_id,
            "boiler.service",
            last_service_on=day.isoformat(),
            note=note,
            audit_detail=day.isoformat(),
        )
        return boiler_detail(conn, boiler_id)
