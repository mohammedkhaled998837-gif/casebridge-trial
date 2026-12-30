"""Stairlifts: tests derive isolation and due dates.

Operations only. Each stairlift states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge
travel time against the stated ceiling and damaged parts against their stated ceiling;
a failed brake, safety sensor isolates, a failed call button is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_ovens_ice_machines import SPECS

install(globals(), SPECS[2])
