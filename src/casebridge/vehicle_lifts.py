"""Vehicle lifts: tests derive isolation and due dates.

Operations only. Each vehicle lift states its limits; the next test due
date derives from the last recorded test, never typed. The load test is judged against rated
capacity and arm wear against its stated ceiling;
a failed safety lock or a failed cable isolates, a failed pad is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_escalators_pressure_vessels import SPECS

install(globals(), SPECS[3])
