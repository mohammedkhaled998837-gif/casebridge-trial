"""Equipment command registry by spec group.

Each group used to copy a parser wrapper and a handlers wrapper
around equipment_common; the group table below is the only
per-group data (specs plus their domain modules, in spec order).
The first group keeps its bespoke wrapper for its two manual commands.
Domain modules derive from the spec plural; the seven domains
whose module name differs declare it in the override table.
"""

import importlib
from types import ModuleType

from .equipment_common import EquipmentSpec
from .equipment_specs import EQUIPMENT_SPECS

EquipmentGroup = tuple[int, tuple[EquipmentSpec, ...], tuple[ModuleType, ...]]

_MODULE_OVERRIDES = {
    "aircon": "aircon_units",
    "auto-door": "automatic_doors",
    "boiler": "heating",
    "compressor": "air_compressors",
    "fridge": "kitchen_fridges",
    "lightning": "lightning_protection",
    "ups": "ups_units",
}


def _module(spec: EquipmentSpec) -> ModuleType:
    name = _MODULE_OVERRIDES.get(
        spec.singular, (spec.plural or spec.singular + "s").replace("-", "_")
    )
    return importlib.import_module(f".{name}", __package__)


EQUIPMENT_GROUPS: tuple[EquipmentGroup, ...] = tuple(
    (version, specs, tuple(_module(spec) for spec in specs)) for version, specs in EQUIPMENT_SPECS
)
