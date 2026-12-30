"""Window cradles: tests derive isolation and due dates.

Operations only. Each window cradle states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge
load test against the stated minimum and damaged wire strands against their stated ceiling;
a failed brake, overspeed governor isolates, a failed beacon is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_ovens_ice_machines import SPECS

install(globals(), SPECS[3])
