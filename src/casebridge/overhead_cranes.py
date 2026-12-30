"""Overhead cranes: tests derive isolation and due dates.

Operations only. Each crane states its limits; the next test due date derives
from the last recorded test, never typed. The load test is judged
against rated capacity and rope wear against its stated ceiling; a
failed brake or limit switch isolates, a failed horn is reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_cranes_conveyors import SPECS

install(globals(), SPECS[0])
