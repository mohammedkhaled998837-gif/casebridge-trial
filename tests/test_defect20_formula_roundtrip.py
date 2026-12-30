"""Formula-safe exports must re-import with the stored values intact.

A phone number starting with ``+`` is ordinary contact data, and a
name may literally start with ``'=``. Export prefixes an apostrophe
so a spreadsheet cannot run the cell as a formula; importing that
export into a fresh clinic must give back exactly what was stored.
"""

from casebridge import csv_import, intakes
from casebridge.store import Store
from tests.conftest import ACTOR


def test_formula_safe_export_reimports_exact_values(store, tmp_path):
    intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=2,
        monthly_income_cents=100000,
        contact="+442071234567",
    )
    intakes.add_person(
        store,
        ACTOR,
        full_name="'=Odd Name",
        language="en",
        household_size=1,
        monthly_income_cents=50000,
        contact="odd@example.org",
    )
    intakes.add_person(
        store,
        ACTOR,
        full_name="=Formula Name",
        language="en",
        household_size=1,
        monthly_income_cents=60000,
        contact="formula@example.org",
    )

    text = csv_import.export_csv_text(store, "persons")
    # The export stays spreadsheet-safe: no cell starts a formula.
    assert "\n=Formula" not in text
    assert ",+442071234567" not in text

    fresh = Store(tmp_path / "fresh.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "persons", text)

    # Hand check: 3 people in, 0 failed, values byte-for-byte.
    assert result["imported"] == 3
    assert result["failed"] == 0
    rows = fresh.conn.execute("SELECT full_name, contact FROM persons ORDER BY id").fetchall()
    assert [(row[0], row[1]) for row in rows] == [
        ("Sam Lee", "+442071234567"),
        ("'=Odd Name", "odd@example.org"),
        ("=Formula Name", "formula@example.org"),
    ]
