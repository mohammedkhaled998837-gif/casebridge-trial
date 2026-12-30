"""A record number too large for SQLite is refused by name, never a crash.

A pasted id with extra digits (99999999999999999999999) overflows
SQLite's 64-bit integer binding. Before the fix that leaked as a raw
OverflowError: the CLI reported "unexpected internal error" and the
screen handler, which catches only named errors, dropped the reply
entirely. The user mistyped a number; the program must say so.
"""

import pytest

from casebridge import helpers
from casebridge.errors import NotFoundError, ValidationError
from casebridge.store import Store

HUGE = 99_999_999_999_999_999_999_999


def test_huge_id_is_refused_by_name(tmp_path):
    store = Store(tmp_path / "clinic.db")
    try:
        with pytest.raises(ValidationError, match="too large"):
            helpers.get_row(store.conn, "intakes", HUGE)
        with pytest.raises(ValidationError, match="too large"):
            store.conn.execute("SELECT * FROM intakes WHERE id = ?", (-HUGE,))
        # Named binds and a plain cursor pass the same guard.
        with pytest.raises(ValidationError, match="too large"):
            store.conn.execute("SELECT * FROM intakes WHERE id = :id", {"id": HUGE})
        with pytest.raises(ValidationError, match="too large"):
            store.conn.cursor().execute("SELECT * FROM intakes WHERE id = ?", (HUGE,))
        with pytest.raises(ValidationError, match="too large"):
            store.conn.executemany(
                "SELECT * FROM intakes WHERE id = :id", [{"id": 1}, {"id": HUGE}]
            )
        # A merely absent id still says not found, not too large.
        with pytest.raises(NotFoundError, match="intake 999 not found"):
            helpers.get_row(store.conn, "intakes", 999)
    finally:
        store.close()
