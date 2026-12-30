"""Pressure washers: tests derive isolation and due dates.

Operations only. Each pressure washer states its limits; the next test due date derives
from the last recorded test, never typed. Tests judge outlet pressure in tenths of a bar
against the stated minimum and hose damage count against its stated ceiling; a failed
pump or trigger isolates, a failed gauge is reported. A failed outcome or an isolating
fault takes it out of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_rainwater_pressure_washers import SPECS

install(globals(), SPECS[1])
