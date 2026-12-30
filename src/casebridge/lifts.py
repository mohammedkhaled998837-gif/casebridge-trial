"""Passenger lifts: services derive due dates and isolation state.

Operations only. Each lift states its service interval; the next
service due date derives from the last recorded service, never typed.
A failed service isolates the lift until a later pass returns it to
use; an advisory keeps it running but is reported. Location and
defects detail never appear in reports.
"""

from . import entries
from .equipment_engine import OUTCOMES as OUTCOMES, LifecycleHooks, install
from .equipment_specs_lifts_boilers import SPECS
from .errors import ValidationError

STATUSES = SPECS[0].statuses


def _pre_record(values: entries.Counts, flags: dict[str, bool], outcome: str) -> None:
    if outcome == "pass" and not flags["alarm_tested"]:
        raise ValidationError("a pass requires the alarm to have been tested")


install(
    globals(),
    SPECS[0],
    LifecycleHooks(
        pre_record=_pre_record,
        entry_keys=tuple(
            "lift_id code status capacity_persons last_service_on next_service_due_on "
            "service_overdue latest_outcome services".split()
        ),
    ),
)
