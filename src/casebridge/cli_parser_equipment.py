"""Bespoke equipment commands: lifts, heating, kitchen fridges, defibrillators."""

from .equipment_common import Add, add_commands
from .equipment_specs_lifts_boilers import SPECS


def _boiler_service_command(add: Add) -> None:
    p = add("boiler-service", "record a boiler service date")
    p.add_argument("boiler_id", type=int)
    p.add_argument("--serviced-on")
    p.add_argument("--note")


def _consumables_command(add: Add) -> None:
    p = add("defibrillator-consumables", "replace pads and/or battery")
    p.add_argument("defibrillator_id", type=int)
    p.add_argument("--pads-expire-on")
    p.add_argument("--battery-expire-on")
    p.add_argument("--note")


def add_bespoke_equipment_commands(add: Add) -> None:
    add_commands(add, SPECS[:1])
    add_commands(add, SPECS[1:2], only=(0, 1))
    _boiler_service_command(add)
    add_commands(add, SPECS[1:2], only=(2, 3, 4, 5))
    add_commands(add, SPECS[2:3])
    add_commands(add, SPECS[3:4], only=(0, 1))
    _consumables_command(add)
    add_commands(add, SPECS[3:4], only=(2, 3, 4, 5))
