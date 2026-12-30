"""Schema migration tests: a v1 database upgrades in place to the current schema."""

import hashlib
import sqlite3

import pytest
from conftest import assert_private_file_mode

from casebridge.store import MIGRATIONS, SCHEMA_VERSION, Store


def _make_v1_db(path):
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute("BEGIN IMMEDIATE")
    for statement in MIGRATIONS[1]:
        conn.execute(statement)
    conn.execute("PRAGMA user_version = 1")
    conn.execute(
        "INSERT INTO persons (full_name, normalized_name, language, household_size,"
        " monthly_income_cents, created_at) VALUES ('Sam Lee', 'sam lee', 'en', 3, 100,"
        " '2026-01-01T00:00:00+00:00')"
    )
    conn.execute("COMMIT")
    conn.close()


@pytest.mark.scratch_db
def test_v1_database_upgrades_to_current_schema(tmp_path):
    path = tmp_path / "old.db"
    _make_v1_db(path)
    store = Store(path)
    try:
        version = store.conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == SCHEMA_VERSION == 50
        tables = {
            row[0]
            for row in store.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert {
            "waitlist_entries",
            "deadline_rules",
            "clinic_sessions",
            "session_bookings",
            "checklist_templates",
            "partners",
            "referral_followups",
            "clinic_currency",
            "disbursement_movements",
        } <= tables
        deadline_cols = {
            row[1] for row in store.conn.execute("PRAGMA table_info(deadlines)").fetchall()
        }
        assert {"rule_id", "occurrence", "parent_deadline_id"} <= deadline_cols
        matter_cols = {row[1] for row in store.conn.execute("PRAGMA table_info(matters)")}
        assert {"outcome_code", "outcome_recorded_on"} <= matter_cols
        # Existing data survives the upgrade untouched.
        assert store.conn.execute("SELECT full_name FROM persons").fetchone()[0] == "Sam Lee"
    finally:
        store.close()


@pytest.mark.scratch_db
def test_reopening_upgraded_database_is_idempotent(tmp_path):
    path = tmp_path / "old.db"
    _make_v1_db(path)
    Store(path).close()
    store = Store(path)
    try:
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert store.conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0] == 1
    finally:
        store.close()


def test_early_migrations_byte_identical_to_handwritten_ddl() -> None:
    """v1-v8 DDL is now declared via table specs; statements must not drift."""
    expected = {
        1: "a1411f5d7f0aaf81ae20bcdfb001dfd5d4eb0da7b46599d55f1289d7b6ba48b8",
        2: "4a2654c7f36e24e707b95f0500a9d5c63c5618f892fa7bdfc1e3ab3e4cf7e422",
        3: "eeed55402a5aa761c69cf11087235aeac6f5f6e60da4e7d80959cb540b661b4d",
        4: "0afa71a5b6dcb979340d5c895133c21a126501e389ca92d80bed330a3bffd1a3",
        5: "b5f7b08e48356aa656ed86109df969d99fb887070210b89ec9d85faa69f5d42e",
        6: "918f110db171e9b14a6227803d24372ea10827ab1f300b7493abf0d5fff56c2b",
        7: "16dba520bad28b289f11efe8624cd6ddaa9f253633937c628debe83321a5ee08",
        8: "e4fe6a2b783206948b61eea1c7f75304b20085ded2e53d0e518e471f53cdc65b",
    }
    for version, digest in expected.items():
        joined = "\0".join(MIGRATIONS[version])
        assert hashlib.sha256(joined.encode()).hexdigest() == digest


def _schema_snapshot(store):
    objects = store.conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
    ).fetchall()
    tables = [row[1] for row in objects if row[0] == "table" and not row[1].startswith("sqlite_")]
    counts = {
        table: store.conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in tables
    }
    return {
        "objects": [tuple(row) for row in objects],
        "user_version": store.conn.execute("PRAGMA user_version").fetchone()[0],
        "application_id": store.conn.execute("PRAGMA application_id").fetchone()[0],
        "encoding": store.conn.execute("PRAGMA encoding").fetchone()[0],
        "counts": counts,
    }


@pytest.mark.scratch_db
def test_new_database_file_builds_from_scratch(tmp_path):
    path = tmp_path / "new.db"
    store = Store(path)
    try:
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert_private_file_mode(path)
    finally:
        store.close()


@pytest.mark.scratch_db
def test_template_copy_schema_equals_scratch_fresh(tmp_path, template_database):
    copied_path = tmp_path / "copied.db"
    template_database.copy_to(copied_path)
    copied = Store(copied_path)
    fresh = Store(tmp_path / "fresh.db")
    try:
        assert _schema_snapshot(copied) == _schema_snapshot(fresh)
        assert_private_file_mode(copied_path)
        assert all(count == 0 for count in _schema_snapshot(copied)["counts"].values())
    finally:
        copied.close()
        fresh.close()


def test_template_build_does_not_bypass_other_threads(tmp_path):
    """Only the template path itself skips the copy.

    A global "building" bypass would let another thread scratch-build
    a live database at the target while the template builds, and the
    finished copy would then overwrite it.
    """
    from conftest import TemplateDatabase

    template = TemplateDatabase(tmp_path / "template.db")
    assert template.is_template_path(tmp_path / "template.db")
    assert not template.is_template_path(tmp_path / "clinic.db")
