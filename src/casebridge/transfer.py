"""JSON export/import of the whole clinic database.

Import is all-or-nothing: the bundle is validated field by field,
then applied in one transaction into an empty database. Unknown
fields, missing tables and dangling references fail loudly instead
of being dropped.
"""

import json
import os
from pathlib import Path
from typing import cast

from . import helpers, history, settings, validation
from .entries import Counts, Record
from .errors import RuleError, ValidationError
from .helpers_tables import TABLE_VERSIONS
from .schema import UPGRADE_GIFT_AID
from .store import SCHEMA_VERSION, Store
from .transfer_tables import TABLE_COLUMNS

TABLE_ORDER = tuple(TABLE_COLUMNS)


def _default_empty(tables: Record, version: int) -> None:
    """Default tables introduced in ``version`` empty for older bundles.

    Derived from the migrations via TABLE_VERSIONS, in TABLE_ORDER, so
    the list can never drift from the schema.
    """
    for table in TABLE_ORDER:
        if TABLE_VERSIONS.get(table) == version:
            tables.setdefault(table, [])


def export_bundle(store: Store) -> Record:
    bundle: Record = {
        "format": "casebridge-export",
        "schema_version": SCHEMA_VERSION,
        "exported_at": helpers.now_iso(),
        "tables": {},
    }
    for table, columns in TABLE_COLUMNS.items():
        if (
            table == "clinic_currency"
            and not store.conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'clinic_currency'"
            ).fetchone()
        ):
            bundle["tables"][table] = []  # no clinic currency declared yet
            continue
        rows = store.conn.execute(
            f"SELECT {', '.join(columns)} FROM {table} ORDER BY id"
        ).fetchall()
        bundle["tables"][table] = [dict(r) for r in rows]
    return bundle


def write_export(store: Store, path: str | Path) -> Record:
    bundle = export_bundle(store)
    target = Path(path)
    if target.is_symlink():
        raise ValidationError(f"refusing to write backup through symlink {target}")
    # Exports identify clients; write owner-only from the first byte.
    fd = helpers.open_private_file(target)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(bundle, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    counts = {t: len(rows) for t, rows in bundle["tables"].items()}
    return {"path": str(target), "counts": counts}


def _validate_bundle(bundle: object) -> Record:
    if not isinstance(bundle, dict):
        raise ValidationError("export bundle must be a JSON object")
    validation.reject_unknown_fields(
        bundle, {"format", "schema_version", "exported_at", "tables"}, "bundle"
    )
    if bundle.get("format") != "casebridge-export":
        raise ValidationError("bundle format must be 'casebridge-export'")
    bundle_version = bundle.get("schema_version")
    if not isinstance(bundle_version, int) or bundle_version not in range(1, SCHEMA_VERSION + 1):
        raise ValidationError(
            f"bundle schema_version {bundle_version!r} does not match supported {SCHEMA_VERSION}"
        )
    tables = bundle.get("tables")
    if not isinstance(tables, dict):
        raise ValidationError("bundle tables must be an object")
    validation.reject_unknown_fields(tables, set(TABLE_COLUMNS), "bundle tables")
    # A table that already existed at the bundle's schema version must
    # be present, even when empty: silently defaulting it to no rows
    # would restore a clinic missing that data (e.g. adverse_parties,
    # the conflict-check opponents). Only tables introduced after the
    # bundle's version may be absent, as in a genuine older export.
    missing_tables = [
        table
        for table in TABLE_ORDER
        if table not in tables
        and (TABLE_VERSIONS.get(table) or SCHEMA_VERSION + 1) <= bundle_version
    ]
    if missing_tables:
        raise ValidationError(f"bundle tables missing table(s): {', '.join(missing_tables)}")
    for table, columns in TABLE_COLUMNS.items():
        rows = tables.get(table, [])
        if not isinstance(rows, list):
            raise ValidationError(f"tables.{table} must be a list")
        seen_ids: set[int] = set()
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValidationError(f"tables.{table}[{index}] must be an object")
            validation.reject_unknown_fields(row, set(columns), f"tables.{table}[{index}]")
            if bundle_version < 51 and table in ("grant_expenses", "petty_transactions"):
                row.setdefault("posted_on", None)
                row.setdefault("corrects_id", None)
            optional = set()
            if bundle_version in range(1, 50):
                # Pre-v50 bundles predate the recorded invoice
                # approval/dispute days and order cancellation day;
                # those rows keep NULL, the day is not invented.
                optional |= {
                    "supplier_invoices": {"approved_on", "disputed_on", "dispute_returned_on"},
                    "purchase_orders": {"cancelled_on"},
                }.get(table, set())
            if bundle_version in range(1, 43):
                # Pre-v43 bundles predate the stated equipment choices;
                # those rows keep the value they were judged by.
                optional |= {
                    "aircon_units": {"cooling_drop_floor_c_x10"},
                    "automatic_doors": {"closing_force_ceiling_n"},
                    "defibrillators": {"check_interval_days"},
                    "solar_arrays": {"fault_ratio_pct", "underperforming_ratio_pct"},
                    "ups_units": {"battery_health_floor_pct"},
                }.get(table, set())
            if bundle_version == 1 and table == "deadlines":
                optional = {"rule_id", "occurrence", "parent_deadline_id"}
            if bundle_version in (1, 2):
                optional |= {
                    "matters": {"outcome_code", "outcome_recorded_on"},
                    "documents": {"template_item_id"},
                    "referrals": {"partner_id"},
                }.get(table, set())
            missing = [c for c in columns if c not in row and c not in optional]
            if missing:
                raise ValidationError(
                    f"tables.{table}[{index}] missing field(s): {', '.join(missing)}"
                )
            row_id = row["id"]
            if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id < 1:
                raise ValidationError(f"tables.{table}[{index}].id must be a positive integer")
            if row_id in seen_ids:
                raise ValidationError(f"tables.{table} has duplicate id {row_id}")
            seen_ids.add(row_id)
    for row in tables.get("clinic_currency", []):
        try:
            settings.currency_exponent(str(row["currency"]))
        except ValueError:
            raise ValidationError(
                f"tables.clinic_currency currency {row['currency']!r} is not an "
                "ISO 4217 currency code"
            ) from None
    if bundle_version in range(1, 50):
        for row in tables.get("supplier_invoices", []):
            row.setdefault("approved_on", None)
            row.setdefault("disputed_on", None)
            row.setdefault("dispute_returned_on", None)
        for row in tables.get("purchase_orders", []):
            row.setdefault("cancelled_on", None)
    if bundle_version in range(1, 43):
        for row in tables.get("aircon_units", []):
            row.setdefault("cooling_drop_floor_c_x10", 50)
        for row in tables.get("automatic_doors", []):
            row.setdefault("closing_force_ceiling_n", 150)
        for row in tables.get("defibrillators", []):
            row.setdefault("check_interval_days", 30)
        for row in tables.get("solar_arrays", []):
            row.setdefault("fault_ratio_pct", 50)
            row.setdefault("underperforming_ratio_pct", 80)
        for row in tables.get("ups_units", []):
            row.setdefault("battery_health_floor_pct", 70)
    if bundle_version == 1:
        # v1 bundles predate waitlist/deadline rules; fill defaults so
        # the insert path sees the current column set.
        for row in tables.get("deadlines", []):
            row.setdefault("rule_id", None)
            row.setdefault("occurrence", None)
            row.setdefault("parent_deadline_id", None)
        tables.setdefault("deadline_rules", [])
        tables.setdefault("waitlist_entries", [])
    if bundle_version in (1, 2):
        # Pre-v3 bundles have no sessions, templates, partners,
        # follow-ups or matter outcomes; default them empty.
        for row in tables.get("matters", []):
            row.setdefault("outcome_code", "")
            row.setdefault("outcome_recorded_on", None)
        for row in tables.get("documents", []):
            row.setdefault("template_item_id", None)
        for row in tables.get("referrals", []):
            row.setdefault("partner_id", None)
        _default_empty(tables, 3)
    if bundle_version in (1, 2, 3):
        # Pre-v4 bundles have no volunteers, funding, feedback or
        # retention records; default them empty.
        _default_empty(tables, 4)
    if bundle_version in (1, 2, 3, 4):
        tables.setdefault("grant_payments", [])
    if bundle_version in (1, 2, 3, 4, 5):
        # Pre-v6 bundles have no outreach/QA/safeguarding/governance.
        _default_empty(tables, 6)
    if bundle_version in (1, 2, 3, 4, 5, 6, 7):
        # Pre-v8 bundles have no impact/wellbeing/QA/partnerships.
        _default_empty(tables, 8)
    if bundle_version in (1, 2, 3, 4, 5, 6):
        # Pre-v7 bundles have no strategy/risks/premises/digital.
        _default_empty(tables, 7)
    if bundle_version in (1, 2, 3, 4, 5, 6, 7, 8, 9):
        # Pre-v10 bundles have no equality/language/supervision/funder.
        _default_empty(tables, 10)
    if bundle_version in (1, 2, 3, 4, 5, 6, 7, 8):
        # Pre-v9 bundles have no involvement/recruitment/records/annual.
        _default_empty(tables, 9)
    return bundle


_SIGNED_CENTS = {"variance_cents"}


def _check_value_types(conn: object, tables: Record) -> None:
    """Refuse wrongly typed imported values by table, row and field.

    SQLite affinity would otherwise convert silently: amount_cents
    "75.00" stores 75, 7500.5 stores fractional cents, true stores 1.
    Types come from the live schema, so the check cannot drift.
    """
    for table in TABLE_ORDER:
        rows = tables.get(table, [])
        if not rows:
            continue
        info = conn.execute(f"PRAGMA table_info({table})").fetchall()  # type: ignore[attr-defined]
        declared = {row[1]: (str(row[2]).upper(), bool(row[3])) for row in info}
        for index, row in enumerate(rows):
            for column in TABLE_COLUMNS[table]:
                if column not in row:
                    continue
                value = row[column]
                kind, not_null = declared.get(column, ("", False))
                where = f"tables.{table}[{index}].{column}"
                if value is None:
                    if not_null:
                        raise ValidationError(f"{where} must not be empty")
                    continue
                if kind == "INTEGER" and (isinstance(value, bool) or not isinstance(value, int)):
                    raise ValidationError(f"{where} must be a whole number, got {value!r}")
                if kind == "TEXT" and not isinstance(value, str):
                    raise ValidationError(f"{where} must be text, got {value!r}")
                if kind == "REAL" and (
                    isinstance(value, bool) or not isinstance(value, (int, float))
                ):
                    raise ValidationError(f"{where} must be a number, got {value!r}")
                if (
                    column.endswith("_cents")
                    and column not in _SIGNED_CENTS
                    and isinstance(value, int)
                    and value < 0
                ):
                    raise ValidationError(f"{where} must not be negative, got {value}")


def import_bundle(store: Store, actor: str, bundle: object) -> Record:
    actor = helpers.require_actor(actor)
    validated = _validate_bundle(bundle)
    tables = validated["tables"]
    with store.write() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS clinic_currency ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), currency TEXT NOT NULL)"
        )
        for table in TABLE_ORDER:
            existing = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if existing:
                raise RuleError(
                    f"import requires an empty database; {table} already has {existing} row(s)"
                )
        _check_value_types(conn, tables)
        for index, change in enumerate(tables.get("status_changes", [])):
            history.check_import(change["previous_values"], f"tables.status_changes[{index}]")
        counts: Counts = {}
        for table in TABLE_ORDER:
            columns = TABLE_COLUMNS[table]
            placeholders = ", ".join("?" for _ in columns)
            for row in tables.get(table, []):
                conn.execute(
                    f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                    tuple(row[c] for c in columns),
                )
            counts[table] = len(tables.get(table, []))
        if validated["schema_version"] < 51:
            for statement in UPGRADE_GIFT_AID:
                conn.execute(statement)
        helpers.audit(conn, actor, "transfer.import", "persons", 0, f"rows={sum(counts.values())}")
    return {"counts": counts, "total_rows": sum(counts.values())}


def read_import_file(path: str | Path) -> Record:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValidationError(f"cannot read import file {path}: {exc}") from None
    try:
        return cast(Record, json.loads(text))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"import file is not valid JSON: {exc}") from None
