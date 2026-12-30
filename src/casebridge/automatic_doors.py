"""Automatic doors: safety checks derive service state and due dates.

Operations only. Each door states its type and check interval; the
next check due date derives from the last recorded check, never
typed. Each door states its own closing-force ceiling at
registration (the clinic's choice, never assumed). A failed
outcome, a failed presence sensor or safety edge,
or a measured closing force above the stated ceiling takes the door
out of service until a later passing check returns it; a pass
requires sensors and safety edge sound with force at or below the
ceiling. Location and defects detail never appear in reports.
"""

from . import helpers
from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_ups_intruder_alarms import SPECS

DOOR_TYPES = ("sliding", "swing", "revolving")


def _derived_latest(item: Record, latest: OptRecord) -> None:
    helpers.latest_fields(
        item, latest, "outcome bool:sensor_ok bool:safety_edge_ok int:closing_force_n"
    )
    item["force_high"] = bool(
        latest
        and item["status"] != "decommissioned"
        and int(latest["closing_force_n"]) > int(item["closing_force_ceiling_n"])
    )


install(
    globals(),
    SPECS[3],
    LifecycleHooks(
        derived_latest=_derived_latest,
        record_rules=(
            "flag:sensor_ok | a pass requires the presence sensor sound\n"
            "flag:safety_edge_ok | a pass requires the safety edge sound\n"
            "closing_force_n<=closing_force_ceiling_n | a pass requires closing force at or "
            "below the stated ceiling\n"
        ),
        sound_rules=("flag:sensor_ok flag:safety_edge_ok closing_force_n<=closing_force_ceiling_n"),
        entry_keys=tuple(
            "door_id code status door_type closing_force_ceiling_n last_check_on "
            "next_check_due_on check_overdue "
            "latest_outcome latest_closing_force_n force_high checks".split()
        ),
        buckets=(("force_high", None),),
        aggregates=(("doors_in_use", lambda entries, in_use: len(in_use)),),
    ),
)
