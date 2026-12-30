"""UPS units: discharge tests derive readiness and due dates.

Operations only. Each unit states its runtime target and test
interval; the next test due date derives from the last recorded
test, never typed. A failed outcome, battery health below the
floor or measured runtime below the stated target makes the unit
not ready until a later passing test returns it; an advisory keeps
it ready but is reported. Location and defects detail never appear
in reports.
"""

from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, LifecycleHooks, install
from .equipment_specs_ups_intruder_alarms import SPECS

STATUSES = SPECS[0].statuses


def _derived_latest(item: Record, latest: OptRecord) -> None:
    item["latest_outcome"] = latest["outcome"] if latest else None
    item["latest_battery_health_pct"] = int(latest["battery_health_pct"]) if latest else None
    item["latest_runtime_min"] = int(latest["runtime_min"]) if latest else None
    item["latest_load_pct"] = int(latest["load_pct"]) if latest else None
    item["battery_weak"] = bool(
        latest
        and item["status"] != "decommissioned"
        and int(latest["battery_health_pct"]) < int(item["battery_health_floor_pct"])
    )
    item["runtime_short"] = bool(
        latest
        and item["status"] != "decommissioned"
        and int(latest["runtime_min"]) < int(item["runtime_target_min"])
    )


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        derived_latest=_derived_latest,
        record_rules=(
            "battery_health_pct>=battery_health_floor_pct | a pass requires battery health at "
            "or above the stated floor\n"
            "runtime_min>=runtime_target_min | a pass requires runtime at or above the stated "
            "target\n"
        ),
        sound_rules=(
            "battery_health_pct>=battery_health_floor_pct runtime_min>=runtime_target_min"
        ),
        entry_keys=tuple(
            "ups_id code status capacity_va runtime_target_min battery_health_floor_pct "
            "last_test_on "
            "next_test_due_on test_overdue latest_outcome latest_battery_health_pct "
            "latest_runtime_min battery_weak runtime_short tests".split()
        ),
        buckets=(("battery_weak", None), ("runtime_short", None)),
        aggregates=(
            (
                "ready_capacity_va",
                lambda entries, in_use: sum(
                    int(e["capacity_va"]) for e in entries if e["status"] == "ready"
                ),
            ),
        ),
    ),
)
