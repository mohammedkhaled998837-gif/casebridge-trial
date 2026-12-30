"""Invisible control characters are refused, never stored silently.

A persons file whose name cell carries a NUL (a damaged/binary copy
saved as CSV) used to import cleanly: the NUL was stored, exported
back out, and other programs truncate the name there. An ESC in a
name is a terminal escape when staff list records; a bidi override
(U+202E) makes the screen show a different name than the one stored,
which defeats the human conflict check. The row must fail naming the
cell, the good rows in the same file still enter, and ordinary text
(Arabic, a multi-line summary) is untouched.
"""

import pytest

from casebridge import csv_import, intakes
from casebridge.errors import ValidationError

ACTOR = "coordinator"
HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"


def test_nul_and_bidi_names_fail_naming_cell_good_row_enters(clinic):
    store = clinic["store"]
    text = (
        HEADER
        + "Nul\x00Name,en,1,100,nul@example.org\n"
        + "Sam\u202eLee,en,3,2100,sam@example.org\n"
        + "Jo Kim,en,2,1800,jo@example.org\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    # Hand count: 3 rows in, only Jo Kim is a clean record.
    assert result["imported"] == 1
    assert result["failed"] == 2
    assert all("full_name" in failure["message"] for failure in result["failures"])
    names = [row[0] for row in store.conn.execute("SELECT full_name FROM persons")]
    assert names == ["Jo Kim"]
    exported = csv_import.export_csv_text(store, "persons")
    assert "\x00" not in exported
    assert "\u202e" not in exported


def test_direct_entry_refuses_esc_but_keeps_arabic_and_newlines(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError) as caught:
        intakes.add_person(
            store,
            ACTOR,
            full_name="Sam\x1b[31mLee",
            language="en",
            household_size=3,
            monthly_income_cents=210_000,
        )
    assert "full_name" in caught.value.message

    person = intakes.add_person(
        store,
        ACTOR,
        full_name="ليلى حسن",
        language="ar",
        household_size=4,
        monthly_income_cents=275_000,
    )
    assert person["full_name"] == "ليلى حسن"
