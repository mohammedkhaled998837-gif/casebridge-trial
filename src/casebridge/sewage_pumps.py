"""Sewage pumping stations: checks derive isolation and due dates.

Operations only. Each station states its pump count, chamber
capacity and high-level threshold; the next check due date derives
from the last recorded check, never typed, and stored volume
derives from the measured level. One failed pump leaves the station
running on its standby and is reported as degraded; every pump
failed, a failed float switch or a failed outcome takes it out of
service until a later passing check returns it. A level at or above
the high threshold and a failed high-level alarm are reported
without isolating the station. Location and defects detail never
appear in reports."""

from .entries import Counts, OptRecord, Record, Row
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_gas_detectors_fire_dampers import SPECS
from .errors import ValidationError


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["stored_litres"] = (
        int(item["chamber_capacity_litres"]) * int(latest["level_pct"]) // 100 if latest else None
    )
    item["degraded"] = bool(
        latest
        and active
        and item["status"] == "in_use"
        and 0 < int(latest["pumps_failed"]) < int(item["pump_count"])
    )
    item["high_level"] = bool(
        latest and active and int(latest["level_pct"]) >= int(item["high_level_pct"])
    )
    item["float_faulty"] = bool(latest and active and not int(latest["float_switch_ok"]))
    item["alarm_faulty"] = bool(latest and active and not int(latest["high_level_alarm_ok"]))


def _record_checks(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> None:
    if values["pumps_running"] + values["pumps_failed"] > int(row["pump_count"]):
        raise ValidationError("pumps_running plus pumps_failed cannot exceed pump_count")
    if outcome != "pass":
        return
    if values["pumps_failed"] or values["pumps_running"] < int(row["pump_count"]):
        raise ValidationError("a pass requires every pump running")
    if not flags["float_switch_ok"] or not flags["high_level_alarm_ok"]:
        raise ValidationError("a pass requires float switch and alarm working")
    if values["level_pct"] >= int(row["high_level_pct"]):
        raise ValidationError("a pass requires the level below the high threshold")


install(
    globals(),
    SPECS[3],
    LifecycleHooks(
        derived=_derived,
        record_checks=_record_checks,
        sound_rules="pumps_failed<pump_count flag:float_switch_ok",
        entry_keys=tuple(
            "station_id code status pump_count chamber_capacity_litres high_level_pct "
            "last_check_on next_check_due_on check_overdue latest_outcome "
            "latest_pumps_running latest_pumps_failed latest_level_pct stored_litres "
            "degraded high_level float_faulty alarm_faulty checks".split()
        ),
        buckets=(
            ("degraded", None),
            ("high_level", None),
            ("float_faulty", None),
            ("alarm_faulty", None),
        ),
    ),
)
