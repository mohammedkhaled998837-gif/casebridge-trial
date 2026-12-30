"""Forklifts: tests derive isolation and due dates.

Operations only. Each forklift states its limits; the next test
due date derives from the last recorded test, never typed. The
load test judged against rated capacity and chain wear against its
stated ceiling; a failed brake or mast isolates, a failed beacon is
reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_forklifts_racking import SPECS

install(globals(), SPECS[0])
