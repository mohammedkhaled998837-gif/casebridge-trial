"""Laundry dryers: tests derive isolation and due dates.

Operations only. Each laundry dryer states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge exhaust temperature
against the stated ceiling and lint blockage against
their stated ceiling;
a failed drum or overheat cutout isolates, a failed display is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_fire_doors_barriers import SPECS

install(globals(), SPECS[3])
