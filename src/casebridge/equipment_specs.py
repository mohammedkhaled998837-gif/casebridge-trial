"""Equipment specs registry (specs only, no domains).

Schema, transfer, CSV and health-count derivations need only the
specs; importing domain modules here would cycle through the store.
Each spec module declares its SPECS; the registry lists them in
declaration order with their schema version key.
"""

import importlib
from typing import cast

from .equipment_common import EquipmentSpec

_SPEC_MODULES: tuple[tuple[int, str], ...] = (
    (26, "equipment_specs_lifts_boilers"),
    (27, "equipment_specs_generators_ev_chargers"),
    (28, "equipment_specs_ups_intruder_alarms"),
    (29, "equipment_specs_lightning_compressors"),
    (30, "equipment_specs_gas_detectors_fire_dampers"),
    (31, "equipment_specs_fume_cupboards_autoclaves"),
    (32, "equipment_specs_forklifts_racking"),
    (33, "equipment_specs_cranes_conveyors"),
    (34, "equipment_specs_escalators_pressure_vessels"),
    (35, "equipment_specs_sprinklers_pool_plant"),
    (36, "equipment_specs_extinguishers_water_heaters"),
    (37, "equipment_specs_fire_doors_barriers"),
    (38, "equipment_specs_ovens_ice_machines"),
    (39, "equipment_specs_scooters_hearing_loops"),
    (40, "equipment_specs_rainwater_pressure_washers"),
)

EQUIPMENT_SPECS: tuple[tuple[int, tuple[EquipmentSpec, ...]], ...] = tuple(
    (
        version_key,
        cast(
            "tuple[EquipmentSpec, ...]",
            vars(importlib.import_module(f".{module}", __package__))["SPECS"],
        ),
    )
    for version_key, module in _SPEC_MODULES
)
