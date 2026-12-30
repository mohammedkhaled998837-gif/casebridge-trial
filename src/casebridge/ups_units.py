"""UPS units: discharge tests derive readiness and due dates.

Operations only. Each unit states its runtime target and test
interval; the next test due date derives from the last recorded
test, never typed. A failed outcome, battery health below the
floor or measured runtime below the stated target makes the unit
not ready until a later passing test returns it; an advisory keeps
it ready but is reported. Location and defects detail never appear
in reports.
"""

from .equipment_engine import OUTCOMES as OUTCOMES, LifecycleHooks, install
from .equipment_specs_ups_intruder_alarms import SPECS

STATUSES = SPECS[0].statuses


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        latest_fields="outcome int:battery_health_pct int:runtime_min int:load_pct",
        derived_flags=(
            "battery_weak:battery_health_pct<battery_health_floor_pct "
            "runtime_short:runtime_min<runtime_target_min"
        ),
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
