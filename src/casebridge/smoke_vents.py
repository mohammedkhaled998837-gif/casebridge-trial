"""Smoke vents: opening tests derive isolation and due dates.

Operations only. Each vent states its free area and minimum opening
angle; the next test due date derives from the last recorded test,
never typed. A failed outcome, an opening angle below the stated
floor, a found obstruction or a failed manual override takes the
vent out of service until a later passing test returns it; a failed
battery backup keeps it in use but is reported, because the vent
then depends on mains power alone. Location and defects detail
never appear in reports."""

from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_gas_detectors_fire_dampers import SPECS


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["angle_short"] = bool(
        latest and active and int(latest["opening_angle_deg"]) < int(item["min_opening_angle_deg"])
    )
    item["battery_faulty"] = bool(latest and active and not int(latest["battery_ok"]))
    item["override_failed"] = bool(latest and active and not int(latest["manual_override_ok"]))
    item["obstructed"] = bool(latest and active and int(latest["obstruction_found"]))


install(
    globals(),
    SPECS[2],
    LifecycleHooks(
        derived=_derived,
        record_rules=(
            "opening_angle_deg>=min_opening_angle_deg | a pass requires the opening angle at or "
            "above the floor\n"
            "!flag:obstruction_found flag:manual_override_ok flag:battery_ok | a pass requires "
            "override, battery and no obstruction\n"
        ),
        sound_rules=(
            "opening_angle_deg>=min_opening_angle_deg flag:manual_override_ok "
            "!flag:obstruction_found"
        ),
        entry_keys=tuple(
            "vent_id code status vent_area_m2_x100 min_opening_angle_deg last_test_on "
            "next_test_due_on test_overdue latest_outcome latest_opening_angle_deg "
            "angle_short battery_faulty override_failed obstructed tests".split()
        ),
        buckets=(
            ("angle_short", None),
            ("battery_faulty", None),
            ("override_failed", None),
            ("obstructed", None),
        ),
        aggregate=(
            "available_area_m2_x100",
            lambda _entries, in_use: sum(int(e["vent_area_m2_x100"]) for e in in_use),
            "before_due",
        ),
    ),
)
