"""Registry of domain attention builders, in declaration order.

Domain builders live in the attention_a-d modules (water_access has
no builder of its own; asbestos_coshh reuses it); equipment builders
derive from the specs.
"""

from .attention_a import (
    assets_attention,
    complaints_attention,
    education_attention,
    policies_attention,
)
from .attention_b import (
    finance_ops_attention,
    rooms_travel_attention,
    rota_safety_attention,
    training_attention,
)
from .attention_c import (
    fire_cleaning_attention,
    interpreters_transport_attention,
    translation_archive_attention,
    visitors_utilities_attention,
)
from .attention_d import air_continuity_attention, asbestos_coshh_attention, pat_reminders_attention
from .equipment_common import attention as equipment_attention
from .equipment_registry import EQUIPMENT_GROUPS

ATTENTION_BUILDERS = (
    education_attention,
    complaints_attention,
    policies_attention,
    assets_attention,
    finance_ops_attention,
    rota_safety_attention,
    rooms_travel_attention,
    training_attention,
    interpreters_transport_attention,
    translation_archive_attention,
    visitors_utilities_attention,
    fire_cleaning_attention,
    pat_reminders_attention,
    asbestos_coshh_attention,
    air_continuity_attention,
    *(
        lambda store, day, specs=specs, modules=modules: equipment_attention(
            specs, modules, store, day
        )
        for _version, specs, modules in EQUIPMENT_GROUPS
    ),
)
