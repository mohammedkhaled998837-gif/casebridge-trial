"""A partner export must re-import into a fresh clinic."""

from casebridge import csv_import, partners
from casebridge.store import Store
from tests.conftest import ACTOR


def test_partner_export_reimports_with_active_flags(store, tmp_path):
    partners.add_partner(
        store,
        ACTOR,
        organisation="Housing Help",
        contact="help@example.org",
        issue_areas="housing",
        response_target_days=5,
    )
    retired = partners.add_partner(
        store,
        ACTOR,
        organisation="Old Shelter",
        contact="old@example.org",
        issue_areas="benefits",
        response_target_days=9,
    )
    partners.deactivate_partner(store, ACTOR, int(retired["id"]))
    text = csv_import.export_csv_text(store, "partners")

    fresh = Store(tmp_path / "fresh.db")
    result = csv_import.import_csv_text(fresh, ACTOR, "partners", text)
    assert result["imported"] == 2
    assert result["failed"] == 0
    rows = fresh.conn.execute(
        "SELECT organisation, response_target_days, active FROM partners ORDER BY organisation"
    ).fetchall()
    # Hand check: Housing Help target 5 stays active (1); Old Shelter
    # target 9 stays inactive (0), never rejected or resurrected.
    assert [(r[0], r[1], r[2]) for r in rows] == [("Housing Help", 5, 1), ("Old Shelter", 9, 0)]
