"""A volunteer export must keep each volunteer's source on re-import."""

from casebridge import csv_import, volunteers
from casebridge.store import Store
from tests.conftest import ACTOR


def test_volunteer_export_reimports_with_sources(store, tmp_path):
    volunteers.add_volunteer(
        store,
        ACTOR,
        full_name="Nadia Farouk",
        applied_on="2026-01-05",
        source="community fair",
        hours_per_week=6,
    )
    volunteers.add_volunteer(
        store,
        ACTOR,
        full_name="Omar Nasser",
        applied_on="2026-01-06",
        source="partner referral",
        hours_per_week=4,
    )

    text = csv_import.export_csv_text(store, "volunteers")
    masked = csv_import.export_csv_text(store, "volunteers", masked=True)

    fresh = Store(tmp_path / "fresh.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "volunteers", text)

    assert result["imported"] == 2
    assert result["failed"] == 0
    rows = fresh.conn.execute(
        "SELECT full_name, source, hours_per_week FROM volunteers ORDER BY full_name"
    ).fetchall()
    # Hand check: Nadia came from the community fair at 6h and Omar
    # from a partner referral at 4h; neither source may vanish when
    # the export is imported into the fresh clinic.
    assert [(row[0], row[1], row[2]) for row in rows] == [
        ("Nadia Farouk", "community fair", 6),
        ("Omar Nasser", "partner referral", 4),
    ]
    assert "community fair" not in masked
    assert "partner referral" not in masked
