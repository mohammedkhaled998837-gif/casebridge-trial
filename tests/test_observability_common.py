"""equipment_counts: keys, order, overdue derivation, identifier guard."""

from __future__ import annotations

import sqlite3

import pytest

from casebridge.observability_common import declared_counts, equipment_counts, gauge_rows


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE water_coolers (id INTEGER, status TEXT,"
        " last_test_on TEXT, test_interval_days INTEGER)"
    )
    conn.execute("CREATE TABLE water_cooler_tests (id INTEGER)")
    conn.executemany(
        "INSERT INTO water_coolers VALUES (?, ?, ?, ?)",
        [
            (1, "out_of_service", None, 30),
            (2, "in_use", None, 30),
            (3, "in_use", "2999-01-01", 30),
            (4, "decommissioned", None, 30),
        ],
    )
    conn.executemany("INSERT INTO water_cooler_tests VALUES (?)", [(1,), (2,)])
    return conn


def test_counts_and_key_order() -> None:
    result = equipment_counts(_conn(), (("water_coolers", "water_cooler", "water_cooler_tests"),))
    assert list(result) == [
        "water_coolers_out_of_service",
        "water_cooler_test_overdue",
        "water_cooler_tests",
    ]
    # Overdue counts the out-of-service unit too (never tested), matching
    # the per-round SQL this replaced; decommissioned is excluded.
    assert result == {
        "water_coolers_out_of_service": 1,
        "water_cooler_test_overdue": 2,
        "water_cooler_tests": 2,
    }


def test_no_test_table_no_count() -> None:
    result = equipment_counts(_conn(), (("water_coolers", "water_cooler", None),))
    assert "water_cooler_tests" not in result


def test_rejects_non_identifier() -> None:
    with pytest.raises(ValueError, match="invalid equipment domain"):
        equipment_counts(_conn(), (("water_coolers; DROP TABLE x", "wc", None),))


def test_declared_counts_tails_sums_and_order() -> None:
    result = declared_counts(
        _conn(),
        (
            "coolers_in_use: water_coolers WHERE status = 'in_use'",
            "cooler_tests: water_cooler_tests",
            "interval_total: SELECT COALESCE(SUM(test_interval_days), 0) FROM water_coolers",
        ),
    )
    assert list(result) == ["coolers_in_use", "cooler_tests", "interval_total"]
    assert result == {"coolers_in_use": 2, "cooler_tests": 2, "interval_total": 120}


def test_declared_counts_rejects_duplicate_and_multi_statement() -> None:
    with pytest.raises(ValueError, match="duplicate count key"):
        declared_counts(_conn(), ("a_count: water_coolers", "a_count: water_coolers"))
    with pytest.raises(ValueError, match="invalid count query"):
        declared_counts(_conn(), ("a_count: water_coolers; DROP TABLE water_coolers",))


def test_declared_counts_rejects_malformed_row() -> None:
    with pytest.raises(ValueError, match="malformed count row"):
        declared_counts(_conn(), ("a_count water_coolers",))


def test_gauge_rows_parse_and_refuse_malformed() -> None:
    assert gauge_rows("\nopen_risks: Risks not yet closed.\n\nopen_cases: Cases open.\n") == (
        ("open_risks", "Risks not yet closed."),
        ("open_cases", "Cases open."),
    )
    for block in ("open risks: x", "open_risks x", "open_risks: ", "Open_Risks: x", "  \n"):
        with pytest.raises(ValueError, match="gauge"):
            gauge_rows(block)
    with pytest.raises(ValueError, match="duplicate"):
        gauge_rows("open_risks: a\nopen_risks: b\n")


def test_count_rows_parse_wrap_and_refuse_malformed() -> None:
    from casebridge.observability_common import count_rows

    assert count_rows(
        "        open_risks: risks WHERE status = 'open'\n"
        "        overdue_actions: actions WHERE due_on < date('now')\n"
        "          AND status = 'open'\n"
    ) == (
        "open_risks: risks WHERE status = 'open'",
        "overdue_actions: actions WHERE due_on < date('now') AND status = 'open'",
    )
    for block in (
        "",
        "open risks: x",
        "open_risks: a; DROP TABLE x",
        "open_risks: a\nopen_risks: b",
        "a_key: t WHERE x = 1\n  ; DROP TABLE t",
    ):
        with pytest.raises(ValueError, match="count"):
            count_rows(block)


def test_count_rows_expand_status_and_today_shorthand() -> None:
    from casebridge.observability_common import count_rows

    assert count_rows(
        "open_risks: risks WHERE @open AND due_on < @today\n"
        "live_units: units WHERE @!retired\n"
        "open_actions: actions WHERE @open+in_progress\n"
        "aliased: actions a WHERE a.@open\n"
    ) == (
        "open_risks: risks WHERE status = 'open' AND due_on < date('now')",
        "live_units: units WHERE status != 'retired'",
        "open_actions: actions WHERE status IN ('open', 'in_progress')",
        "aliased: actions a WHERE a.status = 'open'",
    )
    for block in (
        "a_key: t WHERE @Open",
        "a_key: t WHERE @",
        "a_key: t WHERE @a+",
        "a_key: t WHERE @!a+b",
        "a_key: t WHERE @a-b",
        "a_key: t WHERE x = '@open'",
    ):
        with pytest.raises(ValueError, match="count"):
            count_rows(block)
