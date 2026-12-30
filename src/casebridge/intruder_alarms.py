"""Intruder alarms: panel tests derive service state and due dates.

Operations only. Each panel states its zone count, signalling path
and service interval; the next service due date derives from the
last recorded test, never typed. A failed outcome, any failed zone,
a failed standby battery or failed signalling takes the panel out
of service until a later passing test returns it; a pass requires
every zone tested with none failed. Location and defects detail
never appear in reports.
"""

from .entries import Counts, OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_ups_intruder_alarms import SPECS
from .errors import ValidationError

SIGNALLING = ("dual_path", "single_path", "audible_only")


def _derived_latest(item: Record, latest: OptRecord) -> None:
    item["latest_outcome"] = latest["outcome"] if latest else None
    item["latest_zones_tested"] = int(latest["zones_tested"]) if latest else None
    item["latest_zones_failed"] = int(latest["zones_failed"]) if latest else None
    item["latest_battery_ok"] = bool(latest["battery_ok"]) if latest else None
    item["latest_signalling_ok"] = bool(latest["signalling_ok"]) if latest else None
    item["zones_untested"] = bool(
        latest
        and item["status"] != "decommissioned"
        and int(latest["zones_tested"]) < int(item["zones"])
    )


def _metric_checks(values: Counts) -> None:
    if values["zones_failed"] > values["zones_tested"]:
        raise ValidationError("zones_failed cannot exceed zones_tested")


install(
    globals(),
    SPECS[1],
    LifecycleHooks(
        derived_latest=_derived_latest,
        metric_checks=_metric_checks,
        pre_rules=(
            "zones_failed==0 | a pass requires no failed zones\n"
            "flag:battery_ok | a pass requires the standby battery to hold\n"
            "flag:signalling_ok | a pass requires signalling to reach the receiver\n"
        ),
        record_rules=("zones_tested>=zones | a pass requires every zone tested\n"),
        sound_rules="zones_failed==0 flag:battery_ok flag:signalling_ok",
        entry_keys=tuple(
            "alarm_id code status zones signalling last_service_on next_service_due_on "
            "service_overdue latest_outcome latest_zones_failed zones_untested tests".split()
        ),
        buckets=(("zones_untested", None),),
        aggregates=(
            ("zones_in_use", lambda entries, in_use: sum(int(e["zones"]) for e in in_use)),
        ),
    ),
)
