"""Export row counts must count records, not physical text lines.

A free-text cell may contain a newline (a two-line intake summary).
CSV quoting keeps it one record, so the export result the user reads
must say rows=1 for one intake, never rows=2 because the summary
wrapped onto a second physical line.
"""

from casebridge import csv_import, intakes
from tests.conftest import ACTOR


def test_export_rows_counts_records_not_lines(store, tmp_path):
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=2,
        monthly_income_cents=100000,
        contact="sam@example.org",
    )
    intakes.add_intake(
        store,
        ACTOR,
        person_id=int(person["id"]),
        issue_area="housing",
        summary="Eviction notice received.\nLandlord changed the locks.",
        received_on="2026-01-05",
    )
    intakes.add_intake(
        store,
        ACTOR,
        person_id=int(person["id"]),
        issue_area="benefits",
        summary="Payment stopped.",
        received_on="2026-01-06",
    )

    result = csv_import.write_csv_export(store, "intakes", tmp_path / "intakes.csv")

    # Hand check: 2 intakes stored, one summary has 2 physical lines.
    assert result["rows"] == 2
    text = (tmp_path / "intakes.csv").read_text(encoding="utf-8")
    assert "Eviction notice received.\nLandlord changed the locks." in text
