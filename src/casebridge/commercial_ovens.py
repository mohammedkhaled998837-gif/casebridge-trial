"""Commercial ovens: tests derive isolation and due dates.

Operations only. Each commercial oven states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge
oven temperature against the stated minimum and temperature deviation against its stated ceiling;
a failed thermostat, door seal isolates, a failed display is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_ovens_ice_machines import SPECS

install(globals(), SPECS[0])
