"""Access platforms: tests derive isolation and due dates.

Operations only. Each access platform states its limits; the next test
due date derives from the last recorded test, never typed. The
load test judged against platform capacity; a failed tilt alarm or
emergency descent isolates, a failed battery is reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_forklifts_racking import SPECS

install(globals(), SPECS[2])
