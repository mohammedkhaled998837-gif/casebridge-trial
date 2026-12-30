"""Air compressors: examinations derive isolation and due dates.

Operations only. Each unit states its receiver size and maximum
pressure; the next examination due date derives from the last
recorded examination, never typed. A failed outcome, a failed
relief valve or measured working pressure above the stated maximum
takes the unit out of service until a later passing examination
returns it; a faulty gauge or blocked drain keeps it in use but is
reported. Location and defects detail never appear in reports."""

from . import entries, helpers
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_lightning_compressors import SPECS


def _derived(item: entries.Record, latest: entries.Record | None) -> None:
    active = item["status"] != "decommissioned"
    helpers.latest_flags(
        item,
        latest,
        active,
        "overpressure:working_pressure_bar_x10>max_pressure_bar_x10 "
        "relief_valve_failed:!relief_valve_ok gauge_faulty:!pressure_gauge_ok "
        "drain_blocked:!drain_ok",
    )


install(
    globals(),
    SPECS[1],
    LifecycleHooks(
        derived=_derived,
        record_rules=(
            "flag:relief_valve_ok flag:pressure_gauge_ok flag:drain_ok | a pass requires relief "
            "valve, gauge and drain sound\n"
            "working_pressure_bar_x10<=max_pressure_bar_x10 | a pass requires working pressure at "
            "or below the maximum\n"
        ),
        sound_rules="flag:relief_valve_ok working_pressure_bar_x10<=max_pressure_bar_x10",
        entry_keys=tuple(
            "compressor_id code status receiver_litres max_pressure_bar_x10 "
            "last_examination_on next_examination_due_on examination_overdue "
            "latest_outcome latest_working_pressure_bar_x10 overpressure "
            "relief_valve_failed gauge_faulty drain_blocked examinations".split()
        ),
        buckets=(("overpressure", None), ("gauge_faulty", None), ("drain_blocked", None)),
        aggregate=(
            "in_use_receiver_litres",
            lambda _entries, in_use: helpers.field_sum(in_use, "receiver_litres"),
            "after_never",
        ),
    ),
)
