"""SQLite persistence: schema, migrations, transaction boundary.

The database file is created with 0600 permissions because intake
records identify people seeking legal help. Every multi-row write in
the service layer runs inside :meth:`Store.write`, which takes
``BEGIN IMMEDIATE`` so rule checks re-read state under the write lock.
"""

import os
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar, overload

from .errors import ValidationError
from .schema import MIGRATIONS

SCHEMA_VERSION = 50

# SQLite integers are signed 64-bit. A pasted record number with
# extra digits overflows the bind and leaks as a raw OverflowError:
# the CLI calls it an unexpected internal error and the screen,
# which catches only named errors, drops the reply. Refuse it by
# name at the one place every bind passes through.
_SQLITE_INT_MIN = -(2**63)
_SQLITE_INT_MAX = 2**63 - 1


def _check_bind_values(parameters: Any) -> None:
    values = list(parameters.values()) if isinstance(parameters, Mapping) else parameters
    if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        for value in values:
            if (
                isinstance(value, int)
                and not isinstance(value, bool)
                and not (_SQLITE_INT_MIN <= value <= _SQLITE_INT_MAX)
            ):
                raise ValidationError(
                    "that number is too large to be a record number; check the number you typed"
                )


class _GuardedCursor(sqlite3.Cursor):
    def execute(self, sql: str, parameters: Any = (), /) -> "_GuardedCursor":
        _check_bind_values(parameters)
        return super().execute(sql, parameters)

    def executemany(self, sql: str, seq_of_parameters: Any, /) -> "_GuardedCursor":
        rows = list(seq_of_parameters)
        for parameters in rows:
            _check_bind_values(parameters)
        return super().executemany(sql, rows)


_CursorT = TypeVar("_CursorT", bound=sqlite3.Cursor)


class _GuardedConnection(sqlite3.Connection):
    def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
        _check_bind_values(parameters)
        return super().execute(sql, parameters)

    def executemany(self, sql: str, seq_of_parameters: Any, /) -> sqlite3.Cursor:
        rows = list(seq_of_parameters)
        for parameters in rows:
            _check_bind_values(parameters)
        return super().executemany(sql, rows)

    @overload
    def cursor(self, factory: None = None) -> _GuardedCursor: ...

    @overload
    def cursor(self, factory: Callable[[sqlite3.Connection], _CursorT]) -> _CursorT: ...

    def cursor(
        self, factory: Callable[[sqlite3.Connection], _CursorT] | None = None
    ) -> _CursorT | _GuardedCursor:
        if factory is None:
            return super().cursor(_GuardedCursor)
        return super().cursor(factory)


def private_file_mode_decision(mode: int | None, os_name: str | None = None) -> tuple[bool, str]:
    """The one decision on a private file's permission mode.

    Health reporting and the tests both ask here, so the rule is
    stated once. On POSIX (Linux, macOS) the bits must be exactly
    owner read/write, 0o600 -- never loosened. Windows has no POSIX
    permission bits: chmod there always reports 0o666 for a writable
    file (0o444 read-only) whatever the ACL says, and access comes
    from the user account, so 0o600 means nothing there and must not
    mark a healthy clinic degraded; the exact observable equivalent
    of a private writable file is 0o666, and a read-only 0o444
    still fails. Returns ``(acceptable, note)`` where the note is
    the line health prints either way.
    """
    if mode is None:
        return True, "no database file on disk; permissions do not apply"
    if (os.name if os_name is None else os_name) == "posix":
        if mode == 0o600:
            return True, "database file mode 0o600 is owner-only"
        return False, f"database file mode {oct(mode)} is not 0o600"
    if mode == 0o666:
        return True, (
            "Windows has no POSIX file mode (reported 0o666); access comes from the user account"
        )
    return False, (
        f"Windows file mode {oct(mode)} is not the writable 0o666; "
        "access comes from the user account"
    )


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
                str(self.path),
                isolation_level=None,
                check_same_thread=check_same_thread,
                factory=_GuardedConnection,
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
