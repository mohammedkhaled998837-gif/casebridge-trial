"""A Windows file applied before the canonical file marker must not
apply again after the update.

Before line endings were normalised, the applied-file marker was the
hash of the exact text, so a BOM + CRLF file was stored under that
old marker. The canonical marker for the same rows is different;
checking only the new marker lets the already-applied file in again.
Both markers must be checked together.
"""

import hashlib

import pytest

from casebridge import csv_import
from casebridge.errors import ValidationError

PARTNERS = (
    "organisation,contact,issue_areas,response_target_days\n"
    "Housing Help,help@example.org,housing,5\n"
    "Debt Advice,debt@example.org,consumer,9\n"
)
WINDOWS = "\ufeff" + PARTNERS.replace("\n", "\r\n")


def _store_old_marker(store, first):
    """Rewrite the stored marker to the pre-normalisation one."""
    old_id = hashlib.sha256(WINDOWS.encode("utf-8")).hexdigest()[:16]
    # The simulation only means something if the markers really differ.
    assert old_id != first["file_id"]
    store.conn.execute(
        "UPDATE applied_import_files SET file_id = ? WHERE entity = 'partners'", (old_id,)
    )
    store.conn.commit()
    return old_id


def _partners(store):
    rows = store.conn.execute(
        "SELECT organisation, response_target_days FROM partners ORDER BY id"
    ).fetchall()
    return [tuple(row) for row in rows]


def test_windows_file_applied_under_old_marker_is_refused(store):
    first = csv_import.import_csv_text(store, "coordinator", "partners", WINDOWS)
    assert first["imported"] == 2
    assert first["failed"] == 0
    _store_old_marker(store, first)

    # Preview must see the old marker too, not promise a fresh import.
    preview = csv_import.preview_csv_text(store, "coordinator", "partners", WINDOWS)
    assert preview["imported"] == 0
    assert preview["failed"] == 2
    assert preview["applied"] is False
    assert "already applied" in preview["failures"][0]["message"]

    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, "coordinator", "partners", WINDOWS)

    # Hand check: still exactly the 2 partners, targets 5 and 9.
    assert _partners(store) == [("Housing Help", 5), ("Debt Advice", 9)]


def test_old_windows_marker_also_refuses_lf_resave(store):
    first = csv_import.import_csv_text(store, "coordinator", "partners", WINDOWS)
    assert first["imported"] == 2
    _store_old_marker(store, first)

    # The same rows re-saved with LF endings are the same applied file,
    # even though neither its raw hash nor the canonical marker equals
    # the old Windows marker stored before the update.
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, "coordinator", "partners", PARTNERS)
    assert _partners(store) == [("Housing Help", 5), ("Debt Advice", 9)]

    # A genuinely edited file is a different file and still imports:
    # Housing Help is already stored, so only the renamed row enters.
    edited = PARTNERS.replace("Debt Advice", "Benefits Advice")
    third = csv_import.import_csv_text(store, "coordinator", "partners", edited)
    assert third["imported"] == 1
    assert len(_partners(store)) == 3
