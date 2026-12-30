"""Cold rooms: tests derive isolation and due dates.

Operations only. Each cold room states its limits; the next test due
date derives from the last recorded test, never typed. Pull-down time and door seal gap are
judged against stated ceilings;
a failed compressor or a failed temperature alarm isolates, a failed light is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_escalators_pressure_vessels import SPECS

install(globals(), SPECS[2])
