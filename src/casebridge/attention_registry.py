"""Registry of domain attention builders, in declaration order.

Domain builders live in the attention_a-d modules and are collected
in definition order (water access has no builder of its own;
asbestos_coshh reuses it, so it stays private); equipment builders
derive from the specs.
"""

from collections.abc import Callable
from datetime import date

from . import attention_a, attention_b, attention_c, attention_d
from .attention_common import Item
from .equipment_common import attention as equipment_attention
from .equipment_registry import EQUIPMENT_GROUPS
from .store import Store

Builder = Callable[[Store, date], list[Item]]


def _declared_builders() -> tuple[Builder, ...]:
    builders: list[Builder] = []
    for module in (attention_a, attention_b, attention_c, attention_d):
        for name, value in vars(module).items():
            if name.endswith("_attention") and not name.startswith("_"):
                builders.append(value)
    return tuple(builders)


ATTENTION_BUILDERS: tuple[Builder, ...] = (
    *_declared_builders(),
    *(
        lambda store, day, specs=specs, modules=modules: equipment_attention(
            specs, modules, store, day
        )
        for _version, specs, modules in EQUIPMENT_GROUPS
    ),
)
