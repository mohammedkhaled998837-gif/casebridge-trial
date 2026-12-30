"""Lightning protection: inspections derive isolation and due dates.

Operations only. Each system states its down-conductor count and
earth resistance ceiling; the next inspection due date derives
from the last recorded inspection, never typed. A failed outcome,
any failed conductor, broken continuity or earth resistance above
the stated ceiling takes the system out of service until a later
passing inspection returns it; a failed surge device keeps it in
use but is reported as unprotected. Location and defects detail
never appear in reports."""

from .entries import Counts, OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_lightning_compressors import SPECS
from .errors import ValidationError


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["earth_high"] = bool(
        latest
        and active
        and int(latest["earth_resistance_ohms_x10"]) > int(item["earth_ceiling_ohms_x10"])
    )
    item["conductors_untested"] = bool(
        latest and active and int(latest["conductors_tested"]) < int(item["down_conductors"])
    )
    item["surge_unprotected"] = bool(latest and active and not int(latest["surge_ok"]))


def _metric_checks(values: Counts) -> None:
    if values["conductors_failed"] > values["conductors_tested"]:
        raise ValidationError("conductors_failed cannot exceed conductors_tested")


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        derived=_derived,
        metric_checks=_metric_checks,
        metric_checks_after=2,
        record_rules=(
            "conductors_tested>=down_conductors | a pass requires every down conductor tested\n"
            "conductors_failed==0 flag:continuity_ok flag:surge_ok | a pass requires no failed "
            "conductor or device\n"
            "earth_resistance_ohms_x10<=earth_ceiling_ohms_x10 | a pass requires earth resistance "
            "at or below the ceiling\n"
        ),
        sound_rules=(
            "conductors_failed==0 flag:continuity_ok "
            "earth_resistance_ohms_x10<=earth_ceiling_ohms_x10"
        ),
        entry_keys=tuple(
            "system_id code status down_conductors earth_ceiling_ohms_x10 "
            "last_inspection_on next_inspection_due_on inspection_overdue latest_outcome "
            "latest_conductors_failed latest_earth_resistance_ohms_x10 earth_high "
            "conductors_untested surge_unprotected inspections".split()
        ),
        buckets=(("earth_high", None), ("conductors_untested", None), ("surge_unprotected", None)),
    ),
)
