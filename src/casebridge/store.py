"""SQLite persistence: schema, migrations, transaction boundary.

The database file is created with 0600 permissions because intake
records identify people seeking legal help. Every multi-row write in
the service layer runs inside :meth:`Store.write`, which takes
``BEGIN IMMEDIATE`` so rule checks re-read state under the write lock.
"""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .errors import ValidationError
from .schema import MIGRATIONS

SCHEMA_VERSION = 44


class Store:
    def __init__(
        self, path: str | Path, *, check_same_thread: bool = True, busy_timeout_ms: int = 5000
    ) -> None:
        self.path = Path(path)
        if self.path.parent and not self.path.parent.exists():
            raise ValidationError(f"database directory does not exist: {self.path.parent}")
        existed = self.path.exists()
        try:
            self.conn = sqlite3.connect(
                str(self.path), isolation_level=None, check_same_thread=check_same_thread
            )
        except sqlite3.Error as exc:
            raise ValidationError(f"cannot open database {self.path}: {exc}") from None
        self.conn.row_factory = sqlite3.Row
        # Wait briefly for another writer instead of failing at once;
        # a lock held past the timeout becomes a named error below.
        self.conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
        self.conn.execute("PRAGMA foreign_keys = ON")
        if not existed and str(self.path) != ":memory:":
            os.chmod(self.path, 0o600)
        try:
            self._migrate()
            self._ensure_applied_import_files()
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc):
                raise ValidationError(
                    "database is locked by another program; wait and try again"
                ) from None
            raise

    def _ensure_applied_import_files(self) -> None:
        """Marker table for databases built before it existed.

        Created once and backfilled from the audit log at that
        moment only: afterwards the table is ordinary data, so a
        restore rolls it back with the imported rows instead of
        the preserved audit history re-blocking the file.
        """
        exists = self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'applied_import_files'"
        ).fetchone()
        if exists and self.conn.execute("SELECT COUNT(*) FROM applied_import_files").fetchone()[0]:
            return
        if self.conn.execute(
            "SELECT 1 FROM audit_log WHERE action = 'restore.preserve' LIMIT 1"
        ).fetchone():
            # Audit history was preserved across a restore; its
            # import markers may describe rolled-back data, so skip
            # the backfill. The empty table itself must still exist:
            # a database restored before it was introduced would
            # otherwise crash every import and backup.
            if not exists:
                self.conn.execute(
                    "CREATE TABLE IF NOT EXISTS applied_import_files ("
                    "id INTEGER PRIMARY KEY, entity TEXT NOT NULL, "
                    "file_id TEXT NOT NULL, imported INTEGER NOT NULL, "
                    "created_at TEXT NOT NULL, UNIQUE(entity, file_id))"
                )
            return
        if (
            exists
            and not self.conn.execute(
                "SELECT 1 FROM audit_log WHERE action = 'csv.import'"
                " AND detail NOT LIKE 'imported=0 %' LIMIT 1"
            ).fetchone()
        ):
            # Nothing to backfill: opening the database must not take
            # the write lock, or a second opener during someone else's
            # write fails instead of reading and refusing its own
            # write with the named locked error.
            return
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS applied_import_files ("
                "id INTEGER PRIMARY KEY, entity TEXT NOT NULL, "
                "file_id TEXT NOT NULL, imported INTEGER NOT NULL, "
                "created_at TEXT NOT NULL, UNIQUE(entity, file_id))"
            )
            for row in self.conn.execute(
                "SELECT entity, detail, created_at FROM audit_log "
                "WHERE action = 'csv.import' ORDER BY id"
            ):
                detail = row["detail"]
                marker = "file_id="
                if marker not in detail or "imported=0 " in f"{detail} ":
                    continue
                file_id = detail.split(marker, 1)[1].split()[0]
                imported = detail.split("imported=", 1)[1].split()[0]
                self.conn.execute(
                    "INSERT OR IGNORE INTO applied_import_files "
                    "(entity, file_id, imported, created_at) VALUES (?, ?, ?, ?)",
                    (row["entity"], file_id, int(imported), row["created_at"]),
                )
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def _migrate(self) -> None:
        version = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise ValidationError(
                f"database schema version {version} is newer than supported {SCHEMA_VERSION}"
            )
        while version < SCHEMA_VERSION:
            version += 1
            statements = MIGRATIONS[version]
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                for statement in statements:
                    try:
                        self.conn.execute(statement)
                    except sqlite3.OperationalError as exc:
                        # A fresh database builds current tables from the
                        # specs, so a later ADD COLUMN for a spec field
                        # finds the column already there; an older
                        # database gets it added. Either way it exists.
                        if "duplicate column name" not in str(exc):
                            raise
                self.conn.execute(f"PRAGMA user_version = {version}")
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """One transaction boundary; nested calls join the outer one."""
        if self.conn.in_transaction:
            yield self.conn
            return
        try:
            self.conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc):
                raise ValidationError(
                    "database is locked by another program; wait and try again"
                ) from None
            raise
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")

    def close(self) -> None:
        self.conn.close()
