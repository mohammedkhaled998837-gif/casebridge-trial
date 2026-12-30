"""Present-but-blank optional CSV cells are never program-filled.

An absent optional column is a hand-written file and keeps its
documented default. A column that is present with a blank cell is a
mistake in that row: the program must not invent urgency, kind,
capacity, step-free access, role, or hours -- the row fails naming
the line and cell while good rows in the same file still import.
"""

from casebridge import csv_import, intakes

ACTOR = "coordinator"


def test_blank_optional_cells_fail_by_name_not_invented(clinic):
    store = clinic["store"]
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210000,
        contact="sam@example.org",
    )

    locations = csv_import.import_csv_text(
        store,
        ACTOR,
        "locations",
        "name,kind,capacity,step_free,hearing_loop\n"
        "Riverside Hall,community_venue,30,yes,no\n"
        "Library,,,,\n",
    )
    assert locations["imported"] == 1
    assert locations["failed"] == 1
    assert "line 3" in locations["failures"][0]["message"]
    assert "kind" in locations["failures"][0]["message"]

    intake = csv_import.import_csv_text(
        store,
        ACTOR,
        "intakes",
        "person_id,issue_area,summary,received_on,adverse_parties,urgency\n"
        f"{person['id']},housing,Eviction notice,2026-01-05,,\n",
    )
    assert intake["imported"] == 0
    assert intake["failed"] == 1
    assert "urgency" in intake["failures"][0]["message"]

    board = csv_import.import_csv_text(
        store, ACTOR, "board_members", "full_name,appointed_on,role\nPat Chair,2025-01-01,\n"
    )
    assert board["imported"] == 0
    assert board["failed"] == 1
    assert "role" in board["failures"][0]["message"]

    volunteer = csv_import.import_csv_text(
        store, ACTOR, "volunteers", "full_name,applied_on,hours_per_week\nVera Vol,2026-01-02,\n"
    )
    assert volunteer["imported"] == 0
    assert volunteer["failed"] == 1
    assert "hours_per_week" in volunteer["failures"][0]["message"]

    # Absent optional columns keep the hand-file defaults.
    absent = csv_import.import_csv_text(store, ACTOR, "locations", "name\nAnnex Hall\n")
    assert absent["imported"] == 1 and absent["failed"] == 0
