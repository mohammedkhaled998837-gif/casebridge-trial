"""A malformed CSV file is refused plainly, never half-swallowed.

An unclosed quote used to swallow every following row into one cell:
the good rows vanished and the failure blamed the wrong cell. A cell
over the csv module's default 128 KiB limit escaped as a raw
``_csv.Error``. The file must be refused naming the line and the
quote, with nothing imported, and a huge cell must fail its row
naming the cell.
"""

import pytest

from casebridge import csv_import
from casebridge.errors import ValidationError

ACTOR = "coordinator"

BROKEN = (
    'full_name,language,household_size,monthly_income_cents\n"Sam Lee,en,3,2100\nJo Kim,en,2,1800\n'
)


def test_unclosed_quote_refuses_whole_file_naming_line(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError) as caught:
        csv_import.import_csv_text(store, ACTOR, "persons", BROKEN)
    message = caught.value.message
    assert "quote" in message
    assert "line 2" in message or "line 3" in message
    count = store.conn.execute("SELECT COUNT(*) FROM persons").fetchone()[0]
    assert count == 0

    # Preview refuses the same way, before anything is applied.
    with pytest.raises(ValidationError):
        csv_import.preview_csv_text(store, ACTOR, "persons", BROKEN)

    # Fixing the quote lets the same two rows in: hand total 2.
    fixed = BROKEN.replace('"Sam Lee', '"Sam Lee"')
    result = csv_import.import_csv_text(store, ACTOR, "persons", fixed)
    assert result["imported"] == 2
    assert result["failed"] == 0


def test_huge_cell_fails_row_naming_cell_not_raw_csv_error(clinic):
    store = clinic["store"]
    huge_name = "x" * 200_000
    text = (
        "full_name,language,household_size,monthly_income_cents\n"
        f"{huge_name},en,2,100\n"
        "Jo Kim,en,2,1800\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 1
    assert result["failed"] == 1
    assert "full_name" in result["failures"][0]["message"]
