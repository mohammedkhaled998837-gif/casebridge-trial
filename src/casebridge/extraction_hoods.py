"""Extraction hoods: tests derive isolation and due dates.

Operations only. Each extraction hood states its limits; the next test due
date derives from the last recorded test, never typed. Extraction hood tests judge
face velocity (tenths of m/s) against the stated minimum and blocked filter against their stated
ceiling; a failed fan or damper isolates, a failed light is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_extinguishers_water_heaters import SPECS

install(globals(), SPECS[3])
