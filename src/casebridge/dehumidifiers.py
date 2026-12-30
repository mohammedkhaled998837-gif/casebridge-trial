"""Dehumidifiers: tests derive isolation and due dates.

Operations only. Each dehumidifier states its limits; the next test due date derives
from the last recorded test, never typed. Tests judge extraction rate in litres per day
against the stated minimum and tank level pct against its stated ceiling; a failed
compressor or humidistat isolates, a failed display is reported. A failed outcome or an
isolating fault takes it out of service until a later passing test returns it. Location
and defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_rainwater_pressure_washers import SPECS

install(globals(), SPECS[2])
