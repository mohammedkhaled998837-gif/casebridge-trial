"""The same import file re-saved by another program must not apply
twice. Windows Excel writes CRLF line endings and may add a BOM;
the rows are identical, so the file identity must match and the
second import must be refused as already applied -- partners (or
any register without a per-row duplicate guard) must not double.
"""

import pytest

from casebridge import csv_import
from casebridge.errors import ValidationError

PARTNERS = (
    "organisation,contact,issue_areas,response_target_days\n"
    "Housing Help,help@example.org,housing,5\n"
    "Debt Advice,debt@example.org,consumer,9\n"
)


def test_same_file_with_crlf_and_bom_is_refused(store):
    first = csv_import.import_csv_text(store, "coordinator", "partners", PARTNERS)
    assert first["imported"] == 2
    assert first["failed"] == 0

    # The identical file as Windows Excel re-saves it: BOM + CRLF.
    resaved = "\ufeff" + PARTNERS.replace("\n", "\r\n")
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, "coordinator", "partners", resaved)

    # Hand check: still exactly the 2 partners, targets 5 and 9.
    rows = store.conn.execute(
        "SELECT organisation, response_target_days FROM partners ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in rows] == [("Housing Help", 5), ("Debt Advice", 9)]

    # A genuinely edited file is a different file and still imports.
    edited = PARTNERS.replace("Debt Advice", "Benefits Advice")
    third = csv_import.import_csv_text(store, "coordinator", "partners", edited)
    # Housing Help is already stored, so only the renamed row enters.
    assert third["imported"] == 1
    count = store.conn.execute("SELECT COUNT(*) FROM partners").fetchone()[0]
    assert count == 3
