"""Ice machines: tests derive isolation and due dates.

Operations only. Each ice machine states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge
daily output against the stated minimum and scale buildup against its stated ceiling;
a failed compressor, condenser isolates, a failed display is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_ovens_ice_machines import SPECS

install(globals(), SPECS[1])
