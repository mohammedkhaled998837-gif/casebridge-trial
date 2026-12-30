"""Pool plants: tests derive isolation and due dates.

Operations only. Each pool plant states its limits; the next test due
date derives from the last recorded test, never typed. Pool plant tests judge free
chlorine (tenths of mg/L) against the stated minimum and combined chlorine against its
stated ceiling; a failed circulation pump or dosing unit isolates, a failed gauge is
reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_sprinklers_pool_plant import SPECS

install(globals(), SPECS[1])
