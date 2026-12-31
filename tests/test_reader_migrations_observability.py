"""Open migrations/observability defects, hand-checked.

Migration v4 creates grant_expenses as it was then: voided and
void_reason, no voided_on. The void day arrived at v47 as an
ALTER, so a database upgraded from v4 carries voided_on after
created_at. A fresh database must end with that same column
order, and the v4 statements must stay byte-identical to the
handwritten DDL (the hash test in test_migrations.py).

The same rule holds for the other dated money columns: the petty
void day arrived at v48, not in the v18 petty_transactions
definition, and the decision-reversal columns arrived at v49,
not in the v15 disbursement and expense-claim definitions. A
database at v46 (before all three ALTERs) upgraded to current
and a fresh database must end with the same columns, in the
same order, on every table.

Health deliberately carries database_permissions, the line that
says where file access comes from, so the key snapshot counts
410 keys, not 409.
"""

import sqlite3

import pytest

from casebridge import observability
from casebridge.store import MIGRATIONS, Store


def test_grant_expense_void_day_arrives_at_v47_not_v4(clinic):
    v4_grant_expenses = [statement for statement in MIGRATIONS[4] if "grant_expenses" in statement]
    assert v4_grant_expenses
    assert all("voided_on" not in statement for statement in v4_grant_expenses)
    assert "ALTER TABLE grant_expenses ADD COLUMN voided_on TEXT" in MIGRATIONS[47]

    store = clinic["store"]
    columns = [row[1] for row in store.conn.execute("PRAGMA table_info(grant_expenses)")]
    assert columns[-4:] == ["created_at", "voided_on", "posted_on", "corrects_id"]


def _build_old_database(path, version):
    conn = sqlite3.connect(str(path), isolation_level=None)
    try:
        for step in range(1, version + 1):
            conn.execute("BEGIN IMMEDIATE")
            for statement in MIGRATIONS[step]:
                try:
                    conn.execute(statement)
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc):
                        raise
            conn.execute(f"PRAGMA user_version = {step}")
            conn.execute("COMMIT")
    finally:
        conn.close()


def _columns_by_table(conn):
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
            " AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {
        table: [row[1] for row in conn.execute(f"PRAGMA table_info({table})")] for table in tables
    }


@pytest.mark.scratch_db
def test_v46_upgrade_and_fresh_database_end_with_same_columns(tmp_path):
    # The old steps stay as they were: no late column in the v15 or
    # v18 definitions, each arriving only by its own ALTER.
    v18_petty = [s for s in MIGRATIONS[18] if "petty_transactions" in s]
    assert v18_petty
    assert all("voided_on" not in statement for statement in v18_petty)
    assert "ALTER TABLE petty_transactions ADD COLUMN voided_on TEXT" in MIGRATIONS[48]
    for table in ("matter_disbursements", "client_expense_claims"):
        v15 = [s for s in MIGRATIONS[15] if table in s]
        assert v15
        assert all("decision_reversed_on" not in statement for statement in v15)
        assert all("reversed_decision" not in statement for statement in v15)
        assert f"ALTER TABLE {table} ADD COLUMN decision_reversed_on TEXT" in MIGRATIONS[49]
        assert f"ALTER TABLE {table} ADD COLUMN reversed_decision TEXT" in MIGRATIONS[49]

    # The same rule for the v45/v46/v50 columns: not in the v15
    # or v13 definitions, each arriving only by its own ALTER.
    v15_donations = [s for s in MIGRATIONS[15] if "donations" in s and "CREATE" in s]
    assert v15_donations
    assert all("refunded_on" not in statement for statement in v15_donations)
    assert "ALTER TABLE donations ADD COLUMN refunded_on TEXT" in MIGRATIONS[45]
    for table in ("matter_disbursements", "client_expense_claims"):
        v15 = [s for s in MIGRATIONS[15] if table in s]
        assert all("payment_reversed_on" not in statement for statement in v15)
        assert f"ALTER TABLE {table} ADD COLUMN payment_reversed_on TEXT" in MIGRATIONS[46]
    v13_invoices = [s for s in MIGRATIONS[13] if "supplier_invoices" in s and "CREATE" in s]
    assert v13_invoices
    for column in ("approved_on", "disputed_on", "dispute_returned_on"):
        assert all(column not in statement for statement in v13_invoices)
        assert f"ALTER TABLE supplier_invoices ADD COLUMN {column} TEXT" in MIGRATIONS[50]
    v13_orders = [s for s in MIGRATIONS[13] if "purchase_orders" in s and "CREATE" in s]
    assert v13_orders
    assert all("cancelled_on" not in statement for statement in v13_orders)
    assert "ALTER TABLE purchase_orders ADD COLUMN cancelled_on TEXT" in MIGRATIONS[50]

    fresh = Store(tmp_path / "fresh.db")
    try:
        fresh_columns = _columns_by_table(fresh.conn)
    finally:
        fresh.close()
    # Databases as they stood at v43 and at v46, before the late
    # ALTERs ran, upgrade to the fresh shape exactly.
    for version in (43, 46):
        old_path = tmp_path / f"v{version}.db"
        _build_old_database(old_path, version)
        conn = sqlite3.connect(str(old_path))
        try:
            at_old = _columns_by_table(conn)
        finally:
            conn.close()
        assert "voided_on" not in at_old["grant_expenses"]
        assert "voided_on" not in at_old["petty_transactions"]
        assert "decision_reversed_on" not in at_old["matter_disbursements"]
        assert "reversed_decision" not in at_old["client_expense_claims"]
        if version == 43:
            assert "refunded_on" not in at_old["donations"]
            assert "payment_reversed_on" not in at_old["matter_disbursements"]
            assert "approved_on" not in at_old["supplier_invoices"]
            assert "cancelled_on" not in at_old["purchase_orders"]
            assert "disbursement_movements" not in at_old
        upgraded = Store(old_path)
        try:
            upgraded_columns = _columns_by_table(upgraded.conn)
        finally:
            upgraded.close()
        # Same columns, same order, every table.
        assert upgraded_columns == fresh_columns
    # Each late column sits where its ALTER put it: at the end.
    for register in ("grant_expenses", "petty_transactions"):
        assert fresh_columns[register][-3:] == ["voided_on", "posted_on", "corrects_id"]
    assert fresh_columns["matter_disbursements"][-2:] == [
        "decision_reversed_on",
        "reversed_decision",
    ]
    assert fresh_columns["client_expense_claims"][-2:] == [
        "decision_reversed_on",
        "reversed_decision",
    ]
    assert fresh_columns["donations"][-1] == "refunded_on"
    assert fresh_columns["matter_disbursements"][-3:] == [
        "payment_reversed_on",
        "decision_reversed_on",
        "reversed_decision",
    ]
    assert fresh_columns["supplier_invoices"][-3:] == [
        "approved_on",
        "disputed_on",
        "dispute_returned_on",
    ]
    assert fresh_columns["purchase_orders"][-1] == "cancelled_on"


@pytest.mark.scratch_db
def test_v43_and_v46_databases_with_data_upgrade_without_loss(tmp_path):
    # Hand numbers: a 250.00 donation, a 400.00 purchase order, a
    # 375.00 supplier invoice and a 125.00 disbursement, all
    # recorded before the late dated columns existed. Upgrading
    # must keep every row and amount; the new day columns stay
    # NULL because those days were never recorded.
    for version in (43, 46):
        path = tmp_path / f"data-v{version}.db"
        _build_old_database(path, version)
        conn = sqlite3.connect(str(path), isolation_level=None)
        try:
            conn.execute(
                "INSERT INTO donors (id, name, created_at, updated_at)"
                " VALUES (1, 'Donor', '2026-01-01', '2026-01-01')"
            )
            conn.execute(
                "INSERT INTO donations (id, donor_id, amount_cents, received_on,"
                " created_at, updated_at)"
                " VALUES (1, 1, 25000, '2026-01-02', '2026-01-02', '2026-01-02')"
            )
            conn.execute(
                "INSERT INTO suppliers (id, name, normalized_name, created_at, updated_at)"
                " VALUES (1, 'Supplier', 'supplier', '2026-01-01', '2026-01-01')"
            )
            conn.execute(
                "INSERT INTO purchase_orders (id, supplier_id, title, amount_cents,"
                " requested_by_staff_id, created_at, updated_at)"
                " VALUES (1, 1, 'Paper', 40000, 1, '2026-01-03', '2026-01-03')"
            )
            conn.execute(
                "INSERT INTO supplier_invoices (id, purchase_order_id, invoice_ref,"
                " amount_cents, received_on, due_on, created_at, updated_at)"
                " VALUES (1, 1, 'INV-1', 37500, '2026-01-04', '2026-02-03',"
                " '2026-01-04', '2026-01-04')"
            )
            conn.execute(
                "INSERT INTO matter_disbursements (id, matter_id, description,"
                " amount_cents, incurred_on, requested_by_staff_id,"
                " created_at, updated_at)"
                " VALUES (1, 1, 'Filing fee', 12500, '2026-01-05', 1,"
                " '2026-01-05', '2026-01-05')"
            )
            if version == 46:
                # The movements table already exists while the
                # database is still marked 46, with a 25.00
                # recovery recorded in it: v47 must tolerate the
                # table and keep the row, not fail on its name.
                for statement in MIGRATIONS[47][:2]:
                    conn.execute(
                        statement.replace("IF NOT EXISTS ", "", 1)
                        if "IF NOT EXISTS" in statement
                        else statement
                    )
                conn.execute(
                    "INSERT INTO disbursement_movements (id, disbursement_id, kind,"
                    " amount_cents, moved_on, created_at, updated_at)"
                    " VALUES (1, 1, 'recovery', 2500, '2026-01-06',"
                    " '2026-01-06', '2026-01-06')"
                )
        finally:
            conn.close()
        upgraded = Store(path)
        try:
            assert upgraded.conn.execute("PRAGMA user_version").fetchone()[0] == 51
            donation = upgraded.conn.execute(
                "SELECT amount_cents, received_on, refunded_on FROM donations WHERE id = 1"
            ).fetchone()
            assert tuple(donation) == (25000, "2026-01-02", None)
            order = upgraded.conn.execute(
                "SELECT amount_cents, cancelled_on FROM purchase_orders WHERE id = 1"
            ).fetchone()
            assert tuple(order) == (40000, None)
            invoice = upgraded.conn.execute(
                "SELECT amount_cents, approved_on, disputed_on, dispute_returned_on"
                " FROM supplier_invoices WHERE id = 1"
            ).fetchone()
            assert tuple(invoice) == (37500, None, None, None)
            disbursement = upgraded.conn.execute(
                "SELECT amount_cents, payment_reversed_on, decision_reversed_on"
                " FROM matter_disbursements WHERE id = 1"
            ).fetchone()
            assert tuple(disbursement) == (12500, None, None)
            movements = upgraded.conn.execute(
                "SELECT disbursement_id, kind, amount_cents, moved_on"
                " FROM disbursement_movements ORDER BY id"
            ).fetchall()
            if version == 46:
                assert [tuple(row) for row in movements] == [(1, "recovery", 2500, "2026-01-06")]
            else:
                assert movements == []
        finally:
            upgraded.close()


def test_health_states_where_file_access_comes_from(clinic, uk_limits):
    result = observability.health(clinic["store"])
    assert result["status"] == "ok"
    assert result["database_permissions"]
    assert len(result) == 410
