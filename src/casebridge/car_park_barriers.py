"""Car park barriers: tests derive isolation and due dates.

Operations only. Each car park barrier states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge closing force
against the stated ceiling and damaged parts against
their stated ceiling;
a failed motor or safety loop isolates, a failed beacon is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_fire_doors_barriers import SPECS

install(globals(), SPECS[1])
