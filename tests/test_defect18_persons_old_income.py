"""Defect 18: an old persons file holds income in cents.

The old export wrote ``monthly_income_cents`` as a bare integer of
minor units (210000 for 2100.00) under an ``id`` column; the current
export writes whole units with a decimal point (2100.00). Reading the
old bare integer as whole units multiplies the income by 100, so an
export-shaped file must state its unit explicitly instead of being
guessed either way.
"""

from casebridge import csv_import
from tests.conftest import ACTOR

OLD_EXPORT = (
    "id,full_name,language,household_size,monthly_income_cents,contact\n"
    "1,Mona Ali,ar,3,210000,mona@example.org\n"
)


def test_defect18_old_persons_cents_income_not_multiplied_by_100(store):
    result = csv_import.import_csv_text(store, ACTOR, "persons", OLD_EXPORT)
    # Hand check: 210000 in the old file is 2100.00 in cents, never
    # 210000.00 whole units stored as 21000000.
    assert result["imported"] == 0
    assert result["failed"] == 1
    message = result["failures"][0]["message"]
    assert "monthly_income_cents" in message
    assert "2100.00" in message
    rows = store.conn.execute("SELECT monthly_income_cents FROM persons").fetchall()
    assert rows == []


def test_defect18_persons_income_with_explicit_whole_unit_imports(store):
    text = OLD_EXPORT.replace(",210000,", ",2100.00,")
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 1
    income = store.conn.execute("SELECT monthly_income_cents FROM persons").fetchone()[0]
    assert income == 210_000


def test_defect18_hand_written_plain_income_stays_whole_units(store):
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Mona Ali,ar,3,2100,mona@example.org\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 1
    income = store.conn.execute("SELECT monthly_income_cents FROM persons").fetchone()[0]
    assert income == 210_000
