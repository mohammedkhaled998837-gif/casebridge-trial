"""register_query derives the SELECT from the declared columns."""

from __future__ import annotations

import pytest

from casebridge.csv_register import register_queries, register_query


def test_derives_select_from_columns() -> None:
    columns, sql = register_query("water_coolers", "id code status")
    assert columns == ("id", "code", "status")
    assert sql == "SELECT id, code, status FROM water_coolers ORDER BY id"


def test_rejects_non_identifier_table() -> None:
    with pytest.raises(ValueError, match="invalid register table"):
        register_query("water_coolers; DROP TABLE staff", "id")


def test_rejects_non_identifier_column() -> None:
    with pytest.raises(ValueError, match="invalid register columns"):
        register_query("water_coolers", "id code; DROP")


def test_rejects_empty_columns() -> None:
    with pytest.raises(ValueError, match="invalid register columns"):
        register_query("water_coolers", "")


def test_register_queries_declared_rows() -> None:
    queries = register_queries("persons: id full_name\nlocations=outreach_locations: id name")
    assert queries["persons"] == (
        ("id", "full_name"),
        "SELECT id, full_name FROM persons ORDER BY id",
    )
    assert queries["locations"][1].endswith("FROM outreach_locations ORDER BY id")
    with pytest.raises(ValueError, match="register row"):
        register_queries("persons id full_name")
    with pytest.raises(ValueError, match="register row"):
        register_queries("persons: id\npersons: id")


def test_rejects_duplicate_columns() -> None:
    with pytest.raises(ValueError, match="invalid register columns"):
        register_query("water_coolers", "id code id")
    with pytest.raises(ValueError, match="invalid register columns"):
        register_queries("persons: id full_name id")


def test_register_queries_rejects_trailing_equals() -> None:
    with pytest.raises(ValueError, match="register row"):
        register_queries("persons=: id full_name")
