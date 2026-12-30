"""A spreadsheet header written with spaces around the column names
(``full_name, language, ...``) is accepted by header validation, so
the row values under those names must be read too -- never reported
as empty cells when the cells are full."""

from casebridge import csv_import


def test_spaced_header_names_still_read_their_cells(store):
    text = (
        " full_name , language , household_size , monthly_income_cents \n"
        "Sam Lee,en,2,2100\n"
        "Mona Adel,ar,4,1800.50\n"
    )
    result = csv_import.import_csv_text(store, "coordinator", "persons", text)
    # Hand check: 2 people, incomes 2100.00 and 1800.50 whole units
    # stored as 210000 and 180050 minor units, sum 390050.
    assert result["imported"] == 2
    assert result["failed"] == 0
    rows = store.conn.execute(
        "SELECT full_name, household_size, monthly_income_cents FROM persons ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in rows] == [("Sam Lee", 2, 210000), ("Mona Adel", 4, 180050)]
    assert sum(row[2] for row in rows) == 390050
