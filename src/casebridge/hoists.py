"""Hoists: load tests derive isolation and due dates.

Operations only. Each hoist states its safe working load; the next
thorough-examination due date derives from the last recorded test,
never typed. A failed outcome, a load test below the safe working
load, a failed brake or failed emergency lowering takes the hoist
out of service until a later passing test returns it; a failed
battery keeps it in use but is reported, because it then depends on
mains power alone. Location and defects detail never appear in
reports."""

from . import helpers
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_fume_cupboards_autoclaves import SPECS

install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        derived_flags=(
            "load_short:load_test_pct_swl<$ brake_failed:!brake_ok "
            "emergency_failed:!emergency_lower_ok battery_faulty:!battery_ok"
        ),
        derived_limits=(100,),
        record_rules=(
            "load_test_pct_swl>=100 | a pass requires a load test at or above the safe working "
            "load\n"
            "flag:brake_ok flag:emergency_lower_ok flag:battery_ok | a pass requires brake, "
            "emergency lowering and battery sound\n"
        ),
        sound_rules="load_test_pct_swl>=100 flag:brake_ok flag:emergency_lower_ok",
        entry_keys=tuple(
            "hoist_id code status safe_working_load_kg last_test_on next_test_due_on "
            "test_overdue latest_outcome latest_load_test_pct_swl load_short brake_failed "
            "emergency_failed battery_faulty tests".split()
        ),
        buckets=(
            ("load_short", None),
            ("brake_failed", None),
            ("emergency_failed", None),
            ("battery_faulty", None),
        ),
        aggregate=(
            "available_swl_kg",
            lambda _entries, in_use: sum(
                helpers.row_int(e, "safe_working_load_kg") for e in in_use
            ),
            "before_due",
        ),
    ),
)
