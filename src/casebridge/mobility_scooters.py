"""Mobility scooters: tests derive isolation and due dates.

Operations only. Each mobility scooter states its limits; the next test due date derives
from the last recorded test, never typed. Tests judge battery range against the stated
minimum and tyre wear against its stated ceiling; a failed brake, steering isolates, a
failed light is reported. A failed outcome or an isolating fault takes it out of service
until a later passing test returns it. Location and defects detail never appear in
reports."""

from .equipment_engine import OUTCOMES as OUTCOMES, STATUSES as STATUSES, install
from .equipment_specs_scooters_hearing_loops import SPECS

install(globals(), SPECS[0])
