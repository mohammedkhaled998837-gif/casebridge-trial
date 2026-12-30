"""Welding sets: tests derive isolation and due dates.

Operations only. Each welding set states its limits; the next test due
date derives from the last recorded test, never typed. Welding set tests judge
insulation resistance against the stated minimum and damaged cables against their stated
ceiling; a failed earth clamp or thermal cutout isolates, a failed display is reported.
A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects
detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_sprinklers_pool_plant import SPECS

install(globals(), SPECS[3])
