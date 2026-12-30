"""Waste compactors: tests derive isolation and due dates.

Operations only. Each compactor states its limits; the next test due date derives
from the last recorded test, never typed. The load test is judged
against rated capacity and hydraulic pressure against its stated
ceiling; a failed interlock or ram isolates, a failed beacon is
reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_cranes_conveyors import SPECS

install(globals(), SPECS[3])
