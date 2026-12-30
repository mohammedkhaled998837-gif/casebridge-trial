"""Hearing loops: tests derive isolation and due dates.

Operations only. Each hearing loop states its limits; the next test due date derives
from the last recorded test, never typed. Tests judge field strength against the stated
minimum and background noise against its stated ceiling; a failed amplifier, loop cable
isolates, a failed sign is reported. A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and defects detail never
appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_scooters_hearing_loops import SPECS

install(globals(), SPECS[1])
