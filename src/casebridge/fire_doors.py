"""Fire doors: tests derive isolation and due dates.

Operations only. Each fire door states its limits; the next test due
date derives from the last recorded test, never typed. Tests judge perimeter gap
against the stated ceiling and damaged seals against
their stated ceiling;
a failed closer or latch isolates, a failed signage is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_fire_doors_barriers import SPECS

install(globals(), SPECS[0])
