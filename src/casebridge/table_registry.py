"""Table declarations registry for migration versions 9-26, in version order.

Schema, transfer and CSV derivations all walk these declarations;
declaring the module list once here keeps the three derivations from
each copying the same eighteen imports. Version 15 also declares a
transfer insert order (foreign keys), re-exported for transfer.
Versions 9-14 declare in schema_vNN modules, versions 15-26 in
tables_vNN modules; the registry lists both explicitly in order.
"""

import importlib
from typing import cast

from .table_spec import Table
from .tables_v15_donations import TRANSFER_ORDER_V15

__all__ = ["DECLARED_TABLES", "TABLE_MODULES", "TRANSFER_ORDER_V15"]

TABLE_MODULES = (
    ("schema_v9_involvement", "TABLES_V9"),
    ("schema_v10_equality", "TABLES_V10"),
    ("schema_v11_education", "TABLES_V11"),
    ("schema_v12_probono", "TABLES_V12"),
    ("schema_v13_policies", "TABLES_V13"),
    ("schema_v14_cpd", "TABLES_V14"),
    ("tables_v15_donations", "TABLES_V15"),
    ("tables_v16_rota", "TABLES_V16"),
    ("tables_v17_rooms", "TABLES_V17"),
    ("tables_v18_petty", "TABLES_V18"),
    ("tables_v19_transport", "TABLES_V19"),
    ("tables_v20_translation", "TABLES_V20"),
    ("tables_v21_visitors", "TABLES_V21"),
    ("tables_v22_fire", "TABLES_V22"),
    ("tables_v23_pat", "TABLES_V23"),
    ("tables_v24_water", "TABLES_V24"),
    ("tables_v25_asbestos", "TABLES_V25"),
    ("tables_v26_pest", "TABLES_V26"),
)


def _tables(module_name: str, attr: str) -> tuple[Table, ...]:
    module = importlib.import_module(f".{module_name}", __package__)
    return cast("tuple[Table, ...]", getattr(module, attr))


# Index 0 is migration v9; schema migrations for v15-26 start at [6].
DECLARED_TABLES: tuple[tuple[Table, ...], ...] = tuple(
    _tables(module, attr) for module, attr in TABLE_MODULES
)
