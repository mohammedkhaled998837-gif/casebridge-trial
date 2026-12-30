"""EV charge points: inspections derive availability and due dates.

Operations only. Each charger states its connector, rated power and
inspection interval; the next inspection due date derives from the
last recorded inspection, never typed. A failed inspection, a damaged
cable or an untested earth takes the charger out of service until a
later pass returns it; an advisory keeps it running but is reported.
Location and defects detail never appear in reports.
"""

from .entries import OptRecord, Record
from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, LifecycleHooks, install
from .equipment_specs_generators_ev_chargers import SPECS

CONNECTORS = ("type2", "ccs", "chademo", "three_pin")


def _derived_early(item: Record) -> None:
    item["power_kw"] = int(item["power_kw_x10"]) / 10


def _derived_latest(item: Record, latest: OptRecord) -> None:
    item["latest_outcome"] = latest["outcome"] if latest else None
    item["latest_cable_ok"] = bool(latest["cable_ok"]) if latest else None
    item["latest_earth_tested"] = bool(latest["earth_tested"]) if latest else None


install(
    globals(),
    SPECS[1],
    LifecycleHooks(
        derived_early=_derived_early,
        derived_latest=_derived_latest,
        pre_rules=(
            "flag:cable_ok | a pass requires an undamaged cable\n"
            "flag:earth_tested | a pass requires the earth to have been tested\n"
        ),
        sound_rules="flag:cable_ok flag:earth_tested",
        entry_keys=tuple(
            "charger_id code status connector power_kw last_inspection_on "
            "next_inspection_due_on inspection_overdue latest_outcome inspections".split()
        ),
        aggregates=(
            ("available_kw", lambda entries, in_use: round(sum(e["power_kw"] for e in in_use), 1)),
        ),
    ),
)
