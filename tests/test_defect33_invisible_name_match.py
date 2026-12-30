"""Invisible format characters must not hide a name match.

A name copied from a web page or PDF often carries an invisible
format character (zero-width space, left-to-right mark, word joiner)
inside it. The stored name keeps it, but matching must see through
it: importing the same person twice is a duplicate, and an adverse
party differing from a client only by such a character is still a
conflict. Folding used to turn the invisible character into a
space, so both checks silently passed.
"""

from conftest import ACTOR, CHOICES, make_matter, make_person

from casebridge import csv_import, intakes

HEADER = "full_name,language,household_size,monthly_income_cents,contact\n"
ZWSP = "​"
LRM = "‎"


def test_person_imported_twice_with_invisible_char_is_duplicate(clinic):
    store = clinic["store"]
    text = (
        HEADER
        + "ليلى حسن,ar,4,2750,laila@example.org\n"
        + f"لي{ZWSP}لى حسن,ar,4,2750,laila@example.org\n"
        + "منى حسن,ar,4,2750,laila@example.org\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    # Hand count: 3 rows in; row 2 is person 1 again, row 3 is a
    # different person who merely shares the contact.
    assert result["imported"] == 2
    assert result["failed"] == 1
    assert "duplicate" in result["failures"][0]["message"]
    names = [row[0] for row in store.conn.execute("SELECT full_name FROM persons ORDER BY id")]
    assert names == ["ليلى حسن", "منى حسن"]


def test_adverse_party_with_invisible_char_still_conflicts(clinic):
    store = clinic["store"]
    make_matter(clinic, name="ليلى حسن")
    applicant = make_person(store, name="Other Person")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=applicant["id"],
        issue_area="housing",
        summary="Dispute with neighbour",
        received_on="2026-01-07",
        adverse_parties=[f"لي{LRM}لى حسن"],
    )
    screened = intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    assert screened["conflict_status"] == "hit"
    assert screened["conflict_hits"][0]["kind"] == "adverse_party_is_client"
