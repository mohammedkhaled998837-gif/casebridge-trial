"""Roller shutters: tests derive isolation and due dates.

Operations only. Each shutter states its limits; the next test due date derives
from the last recorded test, never typed. Closing force is judged
against its stated ceiling and damaged slats against their stated
allowance; a failed safety edge or brake isolates, a failed
photocell is reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_cranes_conveyors import SPECS

install(globals(), SPECS[2])
