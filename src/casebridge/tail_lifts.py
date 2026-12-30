"""Tail lifts: tests derive isolation and due dates.

Operations only. Each tail lift states its limits; the next test due
date derives from the last recorded test, never typed. Tail lift tests judge the
load test against rated capacity and damaged parts against their stated ceiling; a
failed hydraulic or safety bar isolates, a failed beacon is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_extinguishers_water_heaters import SPECS

install(globals(), SPECS[2])
