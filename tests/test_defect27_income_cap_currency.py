"""Import income ceiling matches the person service in any currency.

The service stores monthly income in minor units and caps it at
100,000,000 minor units. Import must apply that same ceiling: a JPY
clinic (exponent 0) can import an income the screen accepts, and a
KWD clinic (exponent 3) is refused at the import cell with the real
whole-unit limit instead of a second, different refusal downstream.
"""

from conftest import ACTOR

from casebridge import csv_import

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"


def _import(store, income: str, currency: str):
    text = HEADER + f"Mona Ali,ar,3,{income},\n"
    return csv_import.import_csv_text(store, ACTOR, "persons", text, currency)


def _stored(store) -> list[int]:
    rows = store.conn.execute("SELECT monthly_income_cents FROM persons ORDER BY id").fetchall()
    return [int(row[0]) for row in rows]


def test_import_income_ceiling_matches_service(store):
    # JPY has no minor unit: 5,000,000 yen is 5,000,000 minor units,
    # inside the service ceiling the screen and CLI already accept.
    result = _import(store, "5000000", "JPY")
    assert result["imported"] == 1, result
    assert result["failed"] == 0, result
    assert _stored(store) == [5_000_000]

    # One minor unit past the ceiling is refused naming the cell.
    result = _import(store, "100000001", "JPY")
    assert result["imported"] == 0, result
    assert result["failed"] == 1, result
    assert "monthly_income_cents" in result["failures"][0]["message"]
    assert "100000000" in result["failures"][0]["message"]
    assert _stored(store) == [5_000_000]


def test_import_income_ceiling_kwd_whole_units(store):
    # KWD has 1000 fils per dinar: the 100,000,000 minor-unit ceiling
    # is 100000.000 whole units. Exactly at it imports and stores.
    result = _import(store, "100000.000", "KWD")
    assert result["imported"] == 1, result
    assert _stored(store) == [100_000_000]

    # 500,000 dinars is past it and refused at the cell with the real
    # limit, not passed through to a different downstream refusal.
    result = _import(store, "500000", "KWD")
    assert result["imported"] == 0, result
    assert result["failed"] == 1, result
    assert "monthly_income_cents" in result["failures"][0]["message"]
    assert "100000.000" in result["failures"][0]["message"]
    assert _stored(store) == [100_000_000]
