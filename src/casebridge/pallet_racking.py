"""Pallet racking bays: checks derive isolation and due dates.

Operations only. Each pallet racking bay states its limits; the next check
due date derives from the last recorded check, never typed. The
upright lean judged against its stated ceiling; missing beam clips or a
damaged upright isolate the bay, a missing load notice is reported.
A failed outcome or an isolating fault takes it out
of service until a later passing check returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_forklifts_racking import SPECS

install(globals(), SPECS[1])
