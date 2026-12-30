"""Pressure vessels: tests derive isolation and due dates.

Operations only. Each pressure vessel states its limits; the next test due
date derives from the last recorded test, never typed. Test pressure is judged against design
pressure and wall loss against its stated ceiling;
a failed relief valve or a failed drain valve isolates, a failed nameplate is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_escalators_pressure_vessels import SPECS

install(globals(), SPECS[1])
