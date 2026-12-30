"""Backup generators: load tests derive readiness and due dates.

Operations only. Each generator states its test interval; the next
test due date derives from the last recorded test, never typed. A
failed outcome, a failed start or fuel below the reserve floor makes
the set not ready until a later passing test returns it; an advisory
keeps it ready but is reported. Location and defects detail never
appear in reports.
"""

from . import entries, helpers
from .equipment_engine import OUTCOMES as OUTCOMES, LifecycleHooks, install
from .equipment_specs_generators_ev_chargers import SPECS
from .errors import ValidationError

STATUSES = SPECS[0].statuses
FUEL_RESERVE_PCT = 25


def _derived_latest(item: entries.Record, latest: entries.Record | None) -> None:
    helpers.latest_fields(item, latest, "outcome bool:started_ok int:fuel_pct int:load_pct")
    item["fuel_low"] = bool(
        latest and item["status"] != "decommissioned" and int(latest["fuel_pct"]) < FUEL_RESERVE_PCT
    )


def _pre_record(values: entries.Counts, flags: dict[str, bool], outcome: str) -> None:
    if outcome == "pass" and not flags["started_ok"]:
        raise ValidationError("a pass requires the generator to have started")
    if outcome == "pass" and values["fuel_pct"] < FUEL_RESERVE_PCT:
        raise ValidationError("a pass requires fuel at or above the reserve floor")


def _sound(row: entries.Row, values: entries.Counts, flags: dict[str, bool], outcome: str) -> bool:
    return outcome != "fail" and flags["started_ok"] and values["fuel_pct"] >= FUEL_RESERVE_PCT


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        derived_latest=_derived_latest,
        pre_record=_pre_record,
        sound=_sound,
        entry_keys=tuple(
            "generator_id code status capacity_kva last_test_on next_test_due_on "
            "test_overdue latest_outcome latest_fuel_pct fuel_low tests".split()
        ),
        buckets=(("fuel_low", None),),
    ),
)
