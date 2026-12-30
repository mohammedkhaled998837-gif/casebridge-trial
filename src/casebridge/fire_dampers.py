"""Fire dampers: drop tests derive isolation and due dates.

Operations only. Each damper states its duct size and fusible-link
rating; duct area derives from the stated dimensions and the next
test due date derives from the last recorded test, never typed. A
failed outcome, a damper that does not release, blades closing
below ninety-five percent or a found obstruction takes it out of
service until a later passing test returns it; a damper left
unreset after its test is reported so the duct is not left shut.
Location and defects detail never appear in reports."""

from . import entries, helpers
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_gas_detectors_fire_dampers import SPECS

BLADES_CLOSED_FLOOR_PCT = 95


def _derived_early(item: entries.Record) -> None:
    item["duct_area_m2_x100"] = int(item["duct_width_mm"]) * int(item["duct_height_mm"]) // 10000


def _derived(item: entries.Record, latest: entries.Record | None) -> None:
    active = item["status"] != "decommissioned"
    helpers.latest_flags(
        item,
        latest,
        active,
        "blades_incomplete:blades_closed_pct<$ release_failed:!release_ok "
        "reset_pending:!reset_ok obstructed:obstruction_found",
        100,
    )


install(
    globals(),
    SPECS[1],
    LifecycleHooks(
        derived_early=_derived_early,
        derived=_derived,
        record_rules=(
            "flag:release_ok !flag:obstruction_found | a pass requires release and no obstruction\n"
            f"blades_closed_pct>={BLADES_CLOSED_FLOOR_PCT} | a pass requires blades closing at "
            f"least 95 percent\n"
            "flag:reset_ok | a pass requires the damper reset after the test\n"
        ),
        sound_rules=(
            f"flag:release_ok !flag:obstruction_found blades_closed_pct>={BLADES_CLOSED_FLOOR_PCT}"
        ),
        entry_keys=tuple(
            "damper_id code status duct_width_mm duct_height_mm duct_area_m2_x100 "
            "fusible_link_c last_test_on next_test_due_on test_overdue latest_outcome "
            "latest_blades_closed_pct blades_incomplete release_failed reset_pending "
            "obstructed tests".split()
        ),
        buckets=(
            ("blades_incomplete", None),
            ("release_failed", None),
            ("reset_pending", None),
            ("obstructed", None),
        ),
    ),
)
