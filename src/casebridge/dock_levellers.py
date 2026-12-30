"""Dock levellers: checks derive isolation and due dates.

Operations only. Each leveller states its capacity, platform width
and maximum platform drift under load; the next check due date
derives from the last recorded check, never typed. A failed
outcome, drift above the stated ceiling, a failed lip or failed
hydraulics takes the leveller out of service until a later passing
check returns it; a failed safety leg keeps it in use but is
reported, because maintenance then has no prop. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_fume_cupboards_autoclaves import SPECS

install(
    globals(),
    SPECS[3],
    LifecycleHooks(
        derived_flags=(
            "drift_high:drift_mm>max_drift_mm lip_failed:!lip_ok "
            "hydraulic_failed:!hydraulic_ok safety_leg_faulty:!safety_leg_ok"
        ),
        record_rules=(
            "drift_mm<=max_drift_mm | a pass requires platform drift at or below the stated "
            "ceiling\n"
            "flag:lip_ok flag:hydraulic_ok flag:safety_leg_ok | a pass requires lip, hydraulics "
            "and safety leg sound\n"
        ),
        sound_rules="drift_mm<=max_drift_mm flag:lip_ok flag:hydraulic_ok",
        entry_keys=tuple(
            "leveller_id code status capacity_kg platform_width_mm max_drift_mm "
            "last_check_on next_check_due_on check_overdue latest_outcome latest_drift_mm "
            "drift_high lip_failed hydraulic_failed safety_leg_faulty checks".split()
        ),
        buckets=(
            ("drift_high", None),
            ("lip_failed", None),
            ("hydraulic_failed", None),
            ("safety_leg_faulty", None),
        ),
        aggregate=(
            "available_capacity_kg",
            lambda _entries, in_use: sum(int(e["capacity_kg"]) for e in in_use),
            "before_due",
        ),
    ),
)
