"""table_spec: DDL, CSV register and transfer columns from one declaration."""

from __future__ import annotations

import sqlite3

import pytest

from casebridge.table_spec import Table, export_queries, migrations, parse_tables, transfer_columns

TABLES = (
    Table(
        "widgets",
        "code!u owner_id>@staff? status=active secret_detail=",
        private="secret_detail",
        indexes=("idx_widgets(status, code)", "idx_widgets_owner(owner_id)"),
        constraints=("UNIQUE (owner_id, code)",),
    ),
    Table("gadgets", "widget_id>@widgets", private=""),
)


def test_migrations_ddl_and_indexes() -> None:
    statements = migrations(TABLES)
    assert len(statements) == 4
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE staff (id INTEGER PRIMARY KEY)")
    for statement in statements:
        conn.execute(statement)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(widgets)")]
    assert columns == [
        "id",
        "code",
        "owner_id",
        "status",
        "secret_detail",
        "created_at",
        "updated_at",
    ]
    indexes = {row[1] for row in conn.execute("PRAGMA index_list(widgets)")}
    assert {"idx_widgets", "idx_widgets_owner"} <= indexes


def test_export_queries_exclude_private_detail() -> None:
    queries = export_queries(TABLES)
    assert queries["widgets"] == (
        ("id", "code", "owner_id", "status"),
        "SELECT id, code, owner_id, status FROM widgets ORDER BY id",
    )


def test_transfer_columns_and_order_override() -> None:
    columns = transfer_columns(TABLES)
    assert columns["widgets"][-2:] == ("created_at", "updated_at")
    assert "secret_detail" in columns["widgets"]
    reordered = transfer_columns(TABLES, order=("gadgets", "widgets"))
    assert list(reordered) == ["gadgets", "widgets"]
    with pytest.raises(ValueError, match="transfer order"):
        transfer_columns(TABLES, order=("widgets",))


def test_private_columns_must_exist_in_ddl() -> None:
    bad = (Table("widgets", "code status", private="missing_detail"),)
    with pytest.raises(ValueError, match="private columns"):
        export_queries(bad)


def test_csv_timestamps_opt_in() -> None:
    tables = (Table("widgets", "code", private="", csv_timestamps=True),)
    assert export_queries(tables)["widgets"][0] == ("id", "code", "created_at", "updated_at")


def test_duplicate_table_names_rejected() -> None:
    dup = (*TABLES, TABLES[0])
    for derive in (migrations, export_queries, transfer_columns):
        with pytest.raises(ValueError, match="duplicate table"):
            derive(dup)


def test_token_columns_derive_expected_ddl() -> None:
    tokens = (
        Table(
            "widgets",
            "code!u title! memo status=active note= seats# spare#? rank#3 "
            "owner_id>@staff helper_id>@staff? donation_id>@donations!u "
            "legacy_id>@referrals?u serial#u cadence=90,30,7 version=1.0",
            private="note",
        ),
    )
    (ddl,) = migrations(tokens)
    for fragment in (
        "code TEXT NOT NULL UNIQUE",
        "title TEXT NOT NULL",
        "memo TEXT",
        "status TEXT NOT NULL DEFAULT 'active'",
        "note TEXT NOT NULL DEFAULT ''",
        "seats INTEGER NOT NULL",
        "spare INTEGER",
        "rank INTEGER NOT NULL DEFAULT 3",
        "owner_id INTEGER NOT NULL REFERENCES staff(id)",
        "helper_id INTEGER REFERENCES staff(id)",
        "donation_id INTEGER NOT NULL UNIQUE REFERENCES donations(id)",
        "legacy_id INTEGER UNIQUE REFERENCES referrals(id)",
        "serial INTEGER NOT NULL UNIQUE",
        "cadence TEXT NOT NULL DEFAULT '90,30,7'",
        "version TEXT NOT NULL DEFAULT '1.0'",
    ):
        assert fragment in ddl
    assert "note" not in export_queries(tokens)["widgets"][0]
    assert "note" in transfer_columns(tokens)["widgets"]


def test_invalid_column_token_rejected() -> None:
    bad = (Table("widgets", "code!x", private=""),)
    with pytest.raises(ValueError, match="invalid column token"):
        migrations(bad)


def test_append_only_table_has_no_updated_at() -> None:
    tables = (Table("log_entries", "kind!", private="", updated=False),)
    (ddl,) = migrations(tables)
    assert "created_at TEXT NOT NULL" in ddl
    assert "updated_at" not in ddl
    assert transfer_columns(tables)["log_entries"][-1] == "created_at"


def test_register_entity_name_and_opt_out() -> None:
    tables = (
        Table("involvement_panels", "name! secret=", private="secret", entity="panels"),
        Table("panel_attendance", "attended#0", private="", register=False, updated=False),
    )
    queries = export_queries(tables)
    assert list(queries) == ["panels"]
    assert queries["panels"][0] == ("id", "name")
    assert "FROM involvement_panels" in queries["panels"][1]


def test_csv_order_override_preserves_register_order() -> None:
    tables = (
        Table(
            "queries",
            "question! status=open response=",
            private="response",
            csv_order="id status question",
        ),
    )
    assert export_queries(tables)["queries"][0] == ("id", "status", "question")


def test_csv_order_cannot_export_private_or_unknown_columns() -> None:
    for order in ("id secret", "id secret secret", "id nope", "id code code"):
        bad = (Table("widgets", "code! secret=", private="secret", csv_order=order),)
        with pytest.raises(ValueError, match="invalid csv_order"):
            export_queries(bad)


def test_register_entity_must_be_unique_identifier() -> None:
    dup = (
        Table("widgets", "code!", private="", entity="same"),
        Table("gadgets", "code!", private="", entity="same"),
    )
    with pytest.raises(ValueError, match="duplicate register entities"):
        export_queries(dup)
    bad = (Table("widgets", "code!", private="", entity="Bad Entity!"),)
    with pytest.raises(ValueError, match="invalid register entity"):
        export_queries(bad)


def test_parse_tables_block_facts() -> None:
    tables = parse_tables(
        """
        widgets private=secret_detail,note csv_timestamps
          code!u owner_id>@staff? status=active
            secret_detail= note=
          index idx_widgets(status, code)
          constraint UNIQUE (owner_id, code)
        gadgets private= no_register no_updated entity=gadget_rows
          widget_id>@widgets
        """
    )
    assert tables == (
        Table(
            "widgets",
            "code!u owner_id>@staff? status=active secret_detail= note=",
            private="secret_detail note",
            indexes=("idx_widgets(status, code)",),
            constraints=("UNIQUE (owner_id, code)",),
            csv_timestamps=True,
        ),
        Table(
            "gadgets",
            "widget_id>@widgets",
            private="",
            register=False,
            updated=False,
            entity="gadget_rows",
        ),
    )


def test_parse_tables_refuses_malformed() -> None:
    good = "widgets private=note\n  code!u note=\n"
    assert parse_tables(good)[0].name == "widgets"
    for block in (
        "",
        "Widgets\n  code!u\n",
        good.replace("private=note", "bogus"),
        good.replace("private=note", "private=missing"),
        good.replace("code!u", "code!!"),
        "widgets\n",
        good + good,
        good.replace("private=note", "private=note private=note"),
    ):
        with pytest.raises(ValueError):
            parse_tables(block)


def test_parse_tables_refuses_bad_index_constraint_private() -> None:
    good = "widgets private=note\n  code!u note=\n  index idx_widgets(code)\n"
    assert parse_tables(good)[0].name == "widgets"
    for block in (
        good.replace("idx_widgets(code)", "idx_widgets(missing)"),
        good + "  index idx_widgets(note)\n",
        good + "  constraint BOGUS (((( \n",
        good.replace("private=note", "private=note,note"),
        good + "  constraint UNIQUE (missing)\n",
    ):
        with pytest.raises(ValueError):
            parse_tables(block)


def test_no_created_real_check_and_unique_index() -> None:
    tables = parse_tables(
        """
        links private= no_register no_updated no_created
          left_id>@widgets? right_id>@gadgets? ratio% score%! currency=USD
          constraint CHECK (left_id IS NOT NULL OR right_id IS NOT NULL)
          index unique:idx_links(left_id, right_id)
        """
    )
    assert tables[0].created is False
    assert tables[0].column_names == ("id", "left_id", "right_id", "ratio", "score", "currency")
    ddl, index = migrations(tables)
    assert "ratio REAL," in ddl
    assert "score REAL NOT NULL," in ddl
    assert "currency TEXT NOT NULL DEFAULT 'USD'" in ddl
    assert "created_at" not in ddl
    assert "CHECK (left_id IS NOT NULL OR right_id IS NOT NULL)" in ddl
    assert index == "CREATE UNIQUE INDEX idx_links ON links(left_id, right_id)"
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE widgets (id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE gadgets (id INTEGER PRIMARY KEY)")
    conn.execute(ddl)
    conn.execute(index)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO links DEFAULT VALUES")


def test_check_constraint_refuses_unknown_or_malformed() -> None:
    for constraint in (
        "CHECK (missing IS NOT NULL)",
        "CHECK (left_id IS NULL)",
        "CHECK (left_id > 0)",
    ):
        bad = (Table("links", "left_id>@widgets?", private="", constraints=(constraint,)),)
        with pytest.raises(ValueError, match="constraint"):
            migrations(bad)


def test_partial_unique_index_where_clause() -> None:
    tables = parse_tables(
        """
        responses private= no_register no_updated
          survey_id>@surveys token_hash
          index unique:idx_responses_token(survey_id, token_hash) WHERE token_hash IS NOT NULL
        """
    )
    assert migrations(tables)[1] == (
        "CREATE UNIQUE INDEX idx_responses_token ON responses(survey_id, token_hash)"
        " WHERE token_hash IS NOT NULL"
    )
    bad = (
        Table(
            "responses",
            "token_hash",
            private="",
            indexes=("unique:idx_responses(token_hash) WHERE missing IS NOT NULL",),
        ),
    )
    with pytest.raises(ValueError, match="index on unknown column"):
        migrations(bad)


def test_partial_unique_index_where_in_clause() -> None:
    tables = parse_tables(
        """
        bookings private= no_register no_updated
          session_id>@sessions person_id>@persons status=booked
          index unique:idx_bookings_active(session_id, person_id)
            WHERE status IN ('booked', 'waitlisted')
        """
    )
    assert migrations(tables)[1] == (
        "CREATE UNIQUE INDEX idx_bookings_active ON bookings(session_id, person_id)"
        " WHERE status IN ('booked', 'waitlisted')"
    )
    bad = (
        Table(
            "bookings",
            "status=booked",
            private="",
            indexes=("unique:idx_bookings(status) WHERE status IN ('booked'); DROP TABLE x",),
        ),
    )
    with pytest.raises(ValueError, match="invalid or duplicate index"):
        migrations(bad)
