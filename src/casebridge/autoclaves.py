"""Autoclaves: sterilising tests derive isolation and due dates.

Operations only. Each autoclave states its chamber size, minimum
sterilising temperature and minimum hold; the next test due date
derives from the last recorded test, never typed. A failed outcome,
peak temperature or hold below the stated floors, a failed door
seal or a failed biological indicator takes the autoclave out of
service until a later passing test returns it; a failed pressure
gauge keeps it in use but is reported, because temperature and hold
were still proven. Location and defects detail never appear in
reports."""

from . import helpers
from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_fume_cupboards_autoclaves import SPECS


def _derived(item: Record, latest: OptRecord) -> None:
    active = item["status"] != "decommissioned"
    item.update(
        temp_low=bool(
            latest and active and int(latest["peak_temp_c"]) < int(item["min_sterilising_temp_c"])
        ),
        hold_short=bool(
            latest and active and int(latest["hold_minutes"]) < int(item["min_hold_minutes"])
        ),
        pressure_faulty=bool(latest and active and not int(latest["pressure_gauge_ok"])),
        seal_failed=bool(latest and active and not int(latest["door_seal_ok"])),
        indicator_failed=bool(latest and active and not int(latest["biological_indicator_ok"])),
    )


install(
    globals(),
    SPECS[1],
    LifecycleHooks(
        derived=_derived,
        record_rules=(
            "peak_temp_c>=min_sterilising_temp_c | a pass requires peak temperature at or above "
            "the stated floor\n"
            "hold_minutes>=min_hold_minutes | a pass requires the hold at or above the stated "
            "minutes\n"
            "flag:pressure_gauge_ok flag:door_seal_ok flag:biological_indicator_ok | a pass "
            "requires pressure gauge, door seal and indicator sound\n"
        ),
        sound_rules=(
            "peak_temp_c>=min_sterilising_temp_c hold_minutes>=min_hold_minutes "
            "flag:door_seal_ok flag:biological_indicator_ok"
        ),
        entry_keys=tuple(
            "autoclave_id code status chamber_litres min_sterilising_temp_c "
            "min_hold_minutes last_test_on next_test_due_on test_overdue latest_outcome "
            "latest_peak_temp_c latest_hold_minutes temp_low hold_short pressure_faulty "
            "seal_failed indicator_failed tests".split()
        ),
        buckets=(
            ("temp_low", None),
            ("hold_short", None),
            ("pressure_faulty", None),
            ("seal_failed", None),
            ("indicator_failed", None),
        ),
        aggregate=(
            "available_chamber_litres",
            lambda _entries, in_use: helpers.field_sum(in_use, "chamber_litres"),
            "before_due",
        ),
    ),
)
