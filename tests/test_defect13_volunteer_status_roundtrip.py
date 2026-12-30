"""A volunteer export must re-import into a fresh clinic."""

from casebridge import csv_import, volunteers
from casebridge.store import Store
from tests.conftest import ACTOR


def test_volunteer_export_reimports_with_statuses(store, tmp_path):
    volunteers.add_volunteer(
        store, ACTOR, full_name="Nadia Farouk", applied_on="2026-01-05", hours_per_week=6
    )
    paused = volunteers.add_volunteer(
        store, ACTOR, full_name="Omar Nasser", applied_on="2026-01-06", hours_per_week=4
    )
    # Move Omar along the pipeline by hand: applicant -> screening ->
    # training -> paused is not a direct path, so set the exported
    # status through transitions the program allows.
    volunteers.transition_volunteer(
        store, ACTOR, int(paused["id"]), to_status="screening", on="2026-01-07"
    )
    volunteers.transition_volunteer(
        store, ACTOR, int(paused["id"]), to_status="training", on="2026-01-08"
    )
    text = csv_import.export_csv_text(store, "volunteers")

    fresh = Store(tmp_path / "fresh.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "volunteers", text)
    assert result["imported"] == 2
    assert result["failed"] == 0
    rows = fresh.conn.execute(
        "SELECT full_name, status, hours_per_week FROM volunteers ORDER BY full_name"
    ).fetchall()
    # Hand check: Nadia stays applicant at 6h; Omar stays training at
    # 4h, never rejected for the export's own status column and never
    # reset to applicant.
    assert [(r[0], r[1], r[2]) for r in rows] == [
        ("Nadia Farouk", "applicant", 6),
        ("Omar Nasser", "training", 4),
    ]


def test_volunteer_import_blank_or_unknown_status_named(store):
    header = "full_name,applied_on,status\n"
    blank = csv_import.import_csv_text(
        store, ACTOR, "volunteers", header + "A Person,2026-01-05,\n"
    )
    assert blank["imported"] == 0
    assert "status" in str(blank["failures"])
    result = csv_import.import_csv_text(
        store, ACTOR, "volunteers", header + "B Person,2026-01-05,bogus\n"
    )
    assert result["imported"] == 0
    assert "status" in str(result["failures"])
