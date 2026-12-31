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

# Old claims contain a cumulative payment and its last known day. Preserve
# that evidence before a further instalment overwrites it. Release only
# draft items with a recorded refund, retaining the former membership.
UPGRADE_GIFT_AID = (
    "INSERT INTO gift_aid_movements (claim_id, kind, amount_cents, moved_on, created_at) "
    "SELECT id, 'payment', paid_cents, paid_on, updated_at FROM gift_aid_claims c "
    "WHERE paid_cents > 0 AND paid_on IS NOT NULL AND NOT EXISTS "
    "(SELECT 1 FROM gift_aid_movements WHERE claim_id=c.id AND kind='payment')",
    "INSERT INTO gift_aid_movements "
    "(claim_id, donation_id, kind, amount_cents, moved_on, created_at) "
    "SELECT i.claim_id, i.donation_id, 'removed', i.amount_cents, d.refunded_on, d.updated_at "
    "FROM gift_aid_claim_items i JOIN gift_aid_claims c ON c.id=i.claim_id "
    "JOIN donations d ON d.id=i.donation_id WHERE c.status='draft' "
    "AND d.status='refunded' AND d.refunded_on IS NOT NULL",
    "DELETE FROM gift_aid_claim_items WHERE (claim_id, donation_id) IN "
    "(SELECT claim_id, donation_id FROM gift_aid_movements WHERE kind='removed')",
    "UPDATE gift_aid_claims SET (donation_count, donation_total_cents, reclaim_total_cents) = "
    "(SELECT COUNT(*), COALESCE(SUM(amount_cents),0), COALESCE(SUM(reclaim_cents),0) "
    "FROM gift_aid_claim_items WHERE claim_id=gift_aid_claims.id) "
    "WHERE status='draft' AND id IN "
    "(SELECT claim_id FROM gift_aid_movements WHERE kind='removed')",
)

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
        # The saved clinic currency table was created lazily outside
        # the migrations, so it was missing from every table list
        # derived from them (export/import table versions). Declare
        # it here; IF NOT EXISTS keeps databases that already saved
        # a currency, and the lazy creation stays for databases
        # already marked 46 before this declaration landed.
        "CREATE TABLE IF NOT EXISTS clinic_currency ("
        "id INTEGER PRIMARY KEY CHECK (id = 1), currency TEXT NOT NULL)",
    ],
    # v47: dated money movements, one schema step for both.
    # Each disbursement recovery and the write-off is its own
    # movement row with the day it happened, so a recovery or
    # write-off recorded in April no longer rewrites March's
    # report, and several partial recoveries on different days
    # each count from their own day. Rows recovered or written
    # off before v47 have no movement: their day was never
    # recorded and is not invented, so the detail view keeps
    # their stored totals as the undated part. The same step
    # adds the day a grant expense was voided: without it
    # voiding a March expense in April rewrote March's spent
    # total to zero, because the voided flag alone carried no
    # month. Old voided rows keep NULL and stay out of totals.
    47: [
        # IF NOT EXISTS, like clinic_currency at v46: a database
        # can already carry this table while still marked below
        # 47 (created by a newer build, then rewound), and the
        # upgrade must keep its rows, not fail on the name.
        "CREATE TABLE IF NOT EXISTS disbursement_movements ("
        "id INTEGER PRIMARY KEY, "
        "disbursement_id INTEGER NOT NULL REFERENCES matter_disbursements(id), "
        "kind TEXT NOT NULL, amount_cents INTEGER NOT NULL, "
        "moved_on TEXT NOT NULL, created_at TEXT NOT NULL, "
        "updated_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_disbursement_movements "
        "ON disbursement_movements(disbursement_id, moved_on, id)",
        "ALTER TABLE grant_expenses ADD COLUMN voided_on TEXT",
    ],
    # v48: the day a petty cash transaction was voided. Without
    # it, voiding a March spend in April removed the spend from
    # March's balance and spend window too, rewriting a closed
    # month. Old voids keep NULL: their day was never recorded
    # and is not invented, so they stay out of every balance.
    48: ["ALTER TABLE petty_transactions ADD COLUMN voided_on TEXT"],
    # v49: the day a disbursement / expense decision was reversed
    # and which decision it reversed. Reversing used to erase
    # decided_on and the approver, so reversing a March approval
    # in April rewrote March's report to awaiting-decision with
    # the committed money gone. Old reversed rows keep NULL: their
    # reversal day was never recorded and is not invented.
    49: [
        "ALTER TABLE matter_disbursements ADD COLUMN decision_reversed_on TEXT",
        "ALTER TABLE matter_disbursements ADD COLUMN reversed_decision TEXT",
        "ALTER TABLE client_expense_claims ADD COLUMN decision_reversed_on TEXT",
        "ALTER TABLE client_expense_claims ADD COLUMN reversed_decision TEXT",
    ],
    # v50: the days a supplier invoice was approved, disputed and
    # returned from dispute, and a purchase order was cancelled.
    # Without them a dispute recorded in January rewrote
    # December's procurement report to disputed/unpaid zero,
    # because the status alone carried no month (money case 11:
    # a closed month never changes). Old rows keep NULL: their
    # transition days were never recorded and are not invented,
    # so they present with their stored status.
    50: [
        "ALTER TABLE supplier_invoices ADD COLUMN approved_on TEXT",
        "ALTER TABLE supplier_invoices ADD COLUMN disputed_on TEXT",
        "ALTER TABLE supplier_invoices ADD COLUMN dispute_returned_on TEXT",
        "ALTER TABLE purchase_orders ADD COLUMN cancelled_on TEXT",
    ],
    # Corrections retain their purchase date. Only replacements have a
    # separate posting date and a link to the row they supersede.
    51: [
        *(
            statement
            for table in ("grant_expenses", "petty_transactions")
            for statement in (
                f"ALTER TABLE {table} ADD COLUMN posted_on TEXT",
                f"ALTER TABLE {table} ADD COLUMN corrects_id INTEGER REFERENCES {table}(id)",
                f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{table}_corrects ON {table}(corrects_id)",
            )
        ),
        "CREATE TABLE IF NOT EXISTS gift_aid_movements ("
        "id INTEGER PRIMARY KEY, claim_id INTEGER NOT NULL REFERENCES gift_aid_claims(id), "
        "donation_id INTEGER REFERENCES donations(id), kind TEXT NOT NULL, "
        "amount_cents INTEGER NOT NULL, moved_on TEXT NOT NULL, created_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_aid_movements ON gift_aid_movements(claim_id, moved_on)",
        *UPGRADE_GIFT_AID,
        "CREATE TABLE IF NOT EXISTS status_changes ("
        "id INTEGER PRIMARY KEY, register TEXT NOT NULL, row_id INTEGER NOT NULL, "
        "previous_values TEXT NOT NULL, changed_on TEXT NOT NULL, created_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_status_changes "
        "ON status_changes(register, row_id, changed_on)",
    ],
}
