"""Fire sprinklers: tests derive isolation and due dates.

Operations only. Each fire sprinkler states its limits; the next test due
date derives from the last recorded test, never typed. Sprinkler tests judge head
pressure against the stated minimum and obstructed heads against their stated ceiling; a
failed pump or alarm valve isolates, a failed gauge is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_sprinklers_pool_plant import SPECS

install(globals(), SPECS[0])
