"""Water heaters: tests derive isolation and due dates.

Operations only. Each water heater states its limits; the next test due
date derives from the last recorded test, never typed. Water heater tests judge free
stored temperature against the stated minimum and outlet temperature against its
stated ceiling; a failed thermostat or relief valve isolates, a failed gauge is
reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_extinguishers_water_heaters import SPECS

install(globals(), SPECS[1])
