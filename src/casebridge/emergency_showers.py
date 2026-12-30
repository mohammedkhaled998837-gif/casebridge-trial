"""Emergency showers: activation checks derive isolation and dues.

Operations only. Each unit states its shower and eyewash flow
floors; the next check due date derives from the last recorded
check, never typed. A failed outcome, measured flow below either
stated floor or blocked access takes the unit out of service until
a later passing check returns it; water temperature outside the
tepid band keeps it in use but is reported. Location and defects
detail never appear in reports."""

from . import helpers
from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_lightning_compressors import SPECS

TEPID_MIN_C_X10 = 160
TEPID_MAX_C_X10 = 380


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item["flow_low"] = bool(
        latest
        and active
        and (
            helpers.row_int(latest, "shower_flow_x10")
            < helpers.row_int(item, "shower_flow_floor_x10")
            or helpers.row_int(latest, "eyewash_flow_x10")
            < helpers.row_int(item, "eyewash_flow_floor_x10")
        )
    )
    item["temp_out_of_band"] = bool(
        latest
        and active
        and not TEPID_MIN_C_X10 <= helpers.row_int(latest, "water_temp_c_x10") <= TEPID_MAX_C_X10
    )
    item["access_blocked"] = bool(latest and active and not helpers.row_int(latest, "access_clear"))


install(
    globals(),
    SPECS[3],
    LifecycleHooks(
        derived=_derived,
        record_rules=(
            "shower_flow_x10>=shower_flow_floor_x10 | a pass requires shower flow at or above the "
            "floor\n"
            "eyewash_flow_x10>=eyewash_flow_floor_x10 | a pass requires eyewash flow at or above "
            "the floor\n"
            "flag:access_clear | a pass requires clear access\n"
            f"water_temp_c_x10>={TEPID_MIN_C_X10} | a pass requires water temperature in the "
            f"tepid band\n"
            f"water_temp_c_x10<={TEPID_MAX_C_X10} | a pass requires water temperature in the "
            f"tepid band\n"
        ),
        sound_rules=(
            "flag:access_clear shower_flow_x10>=shower_flow_floor_x10 "
            "eyewash_flow_x10>=eyewash_flow_floor_x10"
        ),
        entry_keys=tuple(
            "shower_id code status shower_flow_floor_x10 eyewash_flow_floor_x10 "
            "last_check_on next_check_due_on check_overdue latest_outcome "
            "latest_shower_flow_x10 latest_eyewash_flow_x10 latest_water_temp_c_x10 "
            "flow_low temp_out_of_band access_blocked checks".split()
        ),
        buckets=(("flow_low", None), ("temp_out_of_band", None), ("access_blocked", None)),
    ),
)
