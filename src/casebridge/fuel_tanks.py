"""Fuel tanks: inspections derive isolation, bund and reserve state.

Operations only. Each tank states its capacity, bund capacity and
reserve level; bund adequacy derives from the 110 percent rule and
the next inspection due date derives from the last recorded
inspection, never typed. A failed outcome, a detected leak or a
contaminated bund takes the tank out of service until a later
passing inspection returns it; a level at or below the stated
reserve is reported as low fuel. Location and defects detail
never appear in reports."""

from . import national
from .entries import Counts, OptRecord, Record, Row
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_lightning_compressors import SPECS
from .errors import ValidationError

FUEL_TYPES = ("diesel", "kerosene", "petrol", "heating_oil", "lpg")


def _derived_mid(item: Record) -> None:
    country = national.selected()
    if country is None:
        item.update(required_bund_litres=None, bund_adequate=None)
        return
    required_bund = (int(item["capacity_litres"]) * country.oil_bund_percent + 99) // 100
    item["required_bund_litres"] = required_bund
    item["bund_adequate"] = int(item["bund_capacity_litres"]) >= required_bund


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["latest_level_litres"] = (
        int(item["capacity_litres"]) * int(latest["level_pct"]) // 100 if latest else None
    )
    item["low_fuel"] = bool(
        latest and active and int(latest["level_pct"]) <= int(item["reserve_pct"])
    )
    item["leak_detected"] = bool(latest and active and int(latest["leak_detected"]))
    item["gauge_faulty"] = bool(latest and active and not int(latest["gauge_ok"]))


def _pre_record(values: Counts, flags: dict[str, bool], outcome: str) -> None:
    if outcome == "pass" and (
        flags["leak_detected"] or flags["bund_contaminated"] or not flags["gauge_ok"]
    ):
        raise ValidationError("a pass requires no leak, a clean bund and a sound gauge")


def _sound(row: Row, values: Counts, flags: dict[str, bool], outcome: str) -> bool:
    return outcome != "fail" and not flags["leak_detected"] and not flags["bund_contaminated"]


install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        derived_mid=_derived_mid,
        derived=_derived,
        pre_record=_pre_record,
        sound=_sound,
        entry_keys=tuple(
            "tank_id code status fuel_type capacity_litres bund_capacity_litres "
            "required_bund_litres bund_adequate reserve_pct last_inspection_on "
            "next_inspection_due_on inspection_overdue latest_outcome latest_level_pct "
            "latest_level_litres low_fuel leak_detected gauge_faulty inspections".split()
        ),
        buckets=(
            (
                "bund_inadequate",
                lambda e: e["bund_adequate"] is False and e["status"] != "decommissioned",
            ),
            ("low_fuel", None),
            ("gauge_faulty", None),
        ),
        aggregate=(
            "stored_litres",
            lambda _entries, in_use: sum(int(e["latest_level_litres"] or 0) for e in in_use),
            "after_never",
        ),
    ),
)
