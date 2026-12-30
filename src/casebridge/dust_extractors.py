"""Dust extractors: tests derive isolation and due dates.

Operations only. Each dust extractor states its limits; the next test
due date derives from the last recorded test, never typed. The
capture velocity judged against its stated floor; a failed duct or
filter isolates, a failed gauge is reported.
A failed outcome or an isolating fault takes it out
of service until a later passing test returns it. Location and
defects detail never appear in reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_forklifts_racking import SPECS

install(globals(), SPECS[3])
