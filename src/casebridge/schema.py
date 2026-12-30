"""Append-only schema migrations, merged from era modules.

Each entry upgrades the database from version-1 to version.
Existing entries are never edited; new schema arrives as a new
version so older databases upgrade in place. Era modules declare
their migration dicts; versions 9-14 derive theirs from their table
declarations, and the registry loads both by name in version order.
"""

import importlib
from typing import cast

from .equipment_common import migrations as equipment_migrations
from .equipment_specs import EQUIPMENT_SPECS
from .table_registry import DECLARED_TABLES, TABLE_MODULES
from .table_spec import migrations

_ERA_SOURCES = (
    ("schema_early", "MIGRATIONS_1_3"),
    ("schema_late", "MIGRATIONS_4_5"),
    ("schema_gov", "MIGRATIONS_6"),
    ("schema_plan", "MIGRATIONS_7"),
    ("schema_people", "MIGRATIONS_8"),
    # Versions 9-14 live in the same modules as their table
    # declarations; derive those sources from the table registry
    # instead of listing the six modules a second time.
    *((module, attr.replace("TABLES_V", "MIGRATIONS_")) for module, attr in TABLE_MODULES[:6]),
)


def _era_migrations(module_name: str, attr: str) -> dict[int, list[str]]:
    module = importlib.import_module(f".{module_name}", __package__)
    return cast("dict[int, list[str]]", getattr(module, attr))


_MIGRATION_SOURCES = tuple(_era_migrations(module, attr) for module, attr in _ERA_SOURCES)
_TABLE_SOURCES = DECLARED_TABLES[6:]
# v43: clinic-stated judgement choices on five registers. Rows
# registered before the choice existed keep the value they were
# judged by; new registrations must state their own (required
# field, no default in the fresh-table DDL where required_fields).
# v44 re-asserts the same additions (see below), so they are
# declared once here and copied into each version's list: the
# statements each version runs are exactly these, in this order.
_V43_ADDITIONS = [
    "ALTER TABLE aircon_units ADD COLUMN cooling_drop_floor_c_x10 INTEGER NOT NULL DEFAULT 50",
    "ALTER TABLE automatic_doors ADD COLUMN closing_force_ceiling_n INTEGER NOT NULL DEFAULT 150",
    "ALTER TABLE defibrillators ADD COLUMN check_interval_days INTEGER NOT NULL DEFAULT 30",
    "ALTER TABLE solar_arrays ADD COLUMN fault_ratio_pct INTEGER NOT NULL DEFAULT 50",
    "ALTER TABLE solar_arrays ADD COLUMN underperforming_ratio_pct INTEGER NOT NULL DEFAULT 80",
    "ALTER TABLE ups_units ADD COLUMN battery_health_floor_pct INTEGER NOT NULL DEFAULT 70",
    # Applied import files are data, not audit history: the
    # marker travels in backups, so restoring a backup rolls
    # the marker back with the rows it imported.
    "CREATE TABLE IF NOT EXISTS applied_import_files ("
    "id INTEGER PRIMARY KEY, entity TEXT NOT NULL, "
    "file_id TEXT NOT NULL, imported INTEGER NOT NULL, "
    "created_at TEXT NOT NULL, UNIQUE(entity, file_id))",
]


MIGRATIONS: dict[int, list[str]] = {
    **{
        version: statements
        for source in _MIGRATION_SOURCES
        for version, statements in source.items()
    },
    **{15 + offset: migrations(tables) for offset, tables in enumerate(_TABLE_SOURCES)},
    **{round_no + 1: equipment_migrations(specs) for round_no, specs in EQUIPMENT_SPECS},
    # v42: audit hash chain (tamper evidence); old rows keep empty
    # hashes and verify as legacy, new rows chain from the last hash.
    42: [
        "ALTER TABLE audit_log ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE audit_log ADD COLUMN entry_hash TEXT NOT NULL DEFAULT ''",
    ],
    43: list(_V43_ADDITIONS),
    # v44: v43 grew after some databases were already marked 43 (the
    # solar/UPS choices merged in, then the defibrillator interval and
    # the applied-import marker), so an early-v43 database can be short
    # of columns the code reads. Re-assert every v43 addition; where a
    # column already landed the duplicate-column tolerance in the
    # migrator makes this a no-op, and rows keep the historical value.
    44: list(_V43_ADDITIONS),
    # v45: the day a donation was refunded. Without it a refund
    # recorded in December rewrote November's report, because the
    # status alone carried no month. Old refunded rows keep NULL:
    # their refund day was never recorded and is not invented.
    45: ["ALTER TABLE donations ADD COLUMN refunded_on TEXT"],
    # v46: the day a disbursement / expense payment was reversed.
    # Reversing used to erase paid_on, so a payment reversed in
    # December rewrote November's report to unpaid. Old reversed
    # rows keep NULL paid_on and NULL here: their days were never
    # recorded and are not invented.
    46: [
        "ALTER TABLE matter_disbursements ADD COLUMN payment_reversed_on TEXT",
        "ALTER TABLE client_expense_claims ADD COLUMN payment_reversed_on TEXT",
    ],
}
