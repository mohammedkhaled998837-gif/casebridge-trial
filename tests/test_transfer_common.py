"""table_columns expands compact specs, preserving order."""

from __future__ import annotations

import pytest

from casebridge.transfer_common import table_columns


def test_expands_and_preserves_order() -> None:
    result = table_columns("staff: id name role\npersons: id full_name")
    assert list(result) == ["staff", "persons"]
    assert result["staff"] == ("id", "name", "role")


def test_rejects_bad_spec() -> None:
    with pytest.raises(ValueError, match="declared row"):
        table_columns("staff; DROP: id")
    with pytest.raises(ValueError, match="declared row"):
        table_columns("staff: ")
    with pytest.raises(ValueError, match="invalid transfer table spec"):
        table_columns("staff: 1id")


def test_default_empty_derives_from_table_versions():
    from casebridge.helpers_tables import TABLE_VERSIONS
    from casebridge.transfer import TABLE_ORDER, _default_empty

    for version in (3, 4, 6, 7, 8, 9, 10):
        tables: dict[str, list] = {}
        _default_empty(tables, version)
        assert list(tables) == [t for t in TABLE_ORDER if TABLE_VERSIONS[t] == version]
        assert all(rows == [] for rows in tables.values())
