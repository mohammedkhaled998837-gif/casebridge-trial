"""Air conditioning units: services judge the measured cooling drop.

Operations only. Each unit states its cooling capacity and service
interval; the next service due date derives from the last recorded
service, never typed. The cooling drop derives from return minus
supply temperature at service: below the unit's stated floor (the
clinic's own choice, required at registration, never assumed) the
unit is cooling poorly, and a failed outcome or a blocked condensate takes
it out of service until a later passing service returns it. A pass
requires the drop at or above the floor with condensate clear.
Location and defects detail never appear in reports.
"""

from . import helpers
from .entries import Counts, OptRecord, Record, Row
from .equipment_engine import OUTCOMES as OUTCOMES, LifecycleHooks, install
from .equipment_specs_ups_intruder_alarms import SPECS
from .errors import ValidationError

STATUSES = SPECS[2].statuses


def _derived_latest(item: Record, latest: OptRecord) -> None:
    helpers.latest_fields(
        item,
        latest,
        "outcome bool:filter_cleaned bool:condensate_clear "
        "int:supply_temp_c_x10 int:return_temp_c_x10",
    )
    item["latest_cooling_drop_c_x10"] = (
        int(latest["return_temp_c_x10"]) - int(latest["supply_temp_c_x10"]) if latest else None
    )
    item["cooling_weak"] = bool(
        latest
        and item["status"] != "decommissioned"
        and int(latest["return_temp_c_x10"]) - int(latest["supply_temp_c_x10"])
        < int(item["cooling_drop_floor_c_x10"])
    )


def _metric_checks(values: Counts) -> None:
    if values["return_temp_c_x10"] < values["supply_temp_c_x10"]:
        raise ValidationError("return temperature cannot be below supply temperature")


def _status_for(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> str:
    if outcome == "fail" or not flags["condensate_clear"]:
        return "out_of_service"
    drop = values["return_temp_c_x10"] - values["supply_temp_c_x10"]
    return "poor_cooling" if drop < int(row["cooling_drop_floor_c_x10"]) else "in_use"


def _event_extra(event: Record, register: Row) -> None:
    event["cooling_drop_c_x10"] = int(event["return_temp_c_x10"]) - int(event["supply_temp_c_x10"])


install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        derived_latest=_derived_latest,
        metric_checks=_metric_checks,
        record_rules=(
            "return_temp_c_x10-supply_temp_c_x10>=cooling_drop_floor_c_x10 | a pass requires "
            "the cooling drop at or above the stated floor\n"
            "flag:condensate_clear | a pass requires the condensate drain clear\n"
        ),
        status_for=_status_for,
        event_extra=_event_extra,
        entry_keys=tuple(
            "unit_id code status cooling_kw_x10 cooling_drop_floor_c_x10 last_service_on "
            "next_service_due_on "
            "service_overdue latest_outcome latest_cooling_drop_c_x10 cooling_weak "
            "services".split()
        ),
        buckets=(("poor_cooling", lambda entry: entry["status"] == "poor_cooling"),),
        aggregates=(
            (
                "cooling_kw_x10_in_use",
                lambda entries, in_use: helpers.field_sum(in_use, "cooling_kw_x10"),
            ),
        ),
    ),
)
