"""Commercial dishwashers: tests derive isolation and due dates.

Operations only. Each commercial dishwasher states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge wash temperature
against the stated minimum and cycle time against
their stated ceiling;
a failed heater or pump isolates, a failed display is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_fire_doors_barriers import SPECS

install(globals(), SPECS[2])
