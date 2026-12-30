"""Heat pumps: tests derive isolation and due dates.

Operations only. Each heat pump states its limits; the next test due date derives from
the last recorded test, never typed. Tests judge coefficient of performance (tenths)
against the stated minimum and refrigerant leak against its stated ceiling; a failed
compressor, fan isolates, a failed display is reported. A failed outcome or an isolating
fault takes it out of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_scooters_hearing_loops import SPECS

install(globals(), SPECS[3])
