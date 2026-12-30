"""Declared command groups in registration order: eras, then domain groups.

Parser and handlers both walk DECLARED_COMMANDS so the group list
and its order are declared once, not copied per consumer. Era
groups come first in the order below, then one group per domain.
Registration order is behaviour: parser help order and dispatch.
"""

import importlib
from typing import cast

from .command_rows import Command

_GROUP_NAMES = (
    "core",
    "ops",
    "gov",
    "plan",
    "people",
    "governance",
    "equality_access",
    "education",
    "complaints",
    "policies",
    "assets",
    "finance_ops",
    "rota_safety",
    "rooms_travel",
    "training",
    "interpreters_transport",
    "translation_archive",
    "visitors_utilities",
    "fire_cleaning",
    "pat_reminders",
    "water_access",
    "asbestos_coshh",
    "air_continuity",
)


def _commands(module_name: str) -> tuple[Command, ...]:
    module = importlib.import_module(f".commands_{module_name}", __package__)
    return cast("tuple[Command, ...]", vars(module)["COMMANDS"])


DECLARED_COMMANDS = tuple(_commands(name) for name in _GROUP_NAMES)
