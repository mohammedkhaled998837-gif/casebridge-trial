"""An intakes file must never enter with its opponents silently lost.

Three ordinary files did exactly that: an old export with no
adverse_parties column at all, a masked export whose opponent cell
reads ***, and a file whose unclosed quote swallowed the opponent
(and every following row) into one cell. Each must be refused with a
message naming the problem; a present column with an empty cell --
the user stating there is no opponent -- still imports.
"""

import pytest

from casebridge import csv_import, intakes
from casebridge.errors import ValidationError
from casebridge.store import Store
from tests.conftest import ACTOR

HEADER = "person_id,issue_area,summary,received_on,urgency,adverse_parties\n"


def _person(store):
    return intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210000,
    )


def _intake_count(store):
    return store.conn.execute("SELECT COUNT(*) FROM intakes").fetchone()[0]


def test_old_file_without_adverse_parties_column_is_refused(store):
    _person(store)
    old_file = (
        "person_id,issue_area,summary,received_on,urgency\n"
        "1,housing,Eviction notice,2026-01-05,high\n"
    )
    with pytest.raises(ValidationError, match="adverse_parties"):
        csv_import.import_csv_text(store, ACTOR, "intakes", old_file)
    # Hand check: nothing entered without its opponents.
    assert _intake_count(store) == 0

    # The same row with the column present -- empty cell, so the
    # user states there is no opponent -- imports as before.
    stated_none = HEADER + "1,housing,Eviction notice,2026-01-05,high,\n"
    result = csv_import.import_csv_text(store, ACTOR, "intakes", stated_none)
    assert result["imported"] == 1
    assert result["failed"] == 0
    assert intakes.list_intakes(store)[0]["adverse_parties"] == []


def test_masked_export_adverse_parties_cell_is_refused(store, tmp_path):
    person = _person(store)
    intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Eviction notice",
        urgency="high",
        received_on="2026-01-05",
        adverse_parties=["Harbor Housing"],
    )
    masked = csv_import.export_csv_text(store, "intakes", masked=True)
    assert "***" in masked

    fresh = Store(tmp_path / "fresh.db")
    _person(fresh)
    result = csv_import.import_csv_text(fresh, ACTOR, "intakes", masked)

    # Hand check: the masked row fails naming the hidden opponent;
    # no intake enters with a party literally named ***.
    assert result["imported"] == 0
    assert result["failed"] == 1
    assert "adverse_parties" in result["failures"][0]["message"]
    assert "masked" in result["failures"][0]["message"]
    assert _intake_count(fresh) == 0


def test_unclosed_quote_refuses_whole_file_and_imports_nothing(store):
    _person(store)
    text = (
        HEADER
        + "1,housing,Eviction notice,2026-01-05,high,Harbor Housing\n"
        + '1,benefits,Benefit stopped,2026-01-06,normal,"City Bank\n'
        + "1,debt,Loan demand,2026-01-07,normal,Quick Loans\n"
    )
    with pytest.raises(ValidationError, match="unclosed quote"):
        csv_import.import_csv_text(store, ACTOR, "intakes", text)
    # Hand check: the good first row does not enter either -- the
    # quote swallows the rest of the file, so no row can be trusted.
    assert _intake_count(store) == 0

    # A properly closed quoted opponent containing a comma is one
    # party and still imports.
    quoted = HEADER + '1,housing,Eviction notice,2026-01-05,high,"Harbor, North Housing"\n'
    result = csv_import.import_csv_text(store, ACTOR, "intakes", quoted)
    assert result["imported"] == 1
    assert result["failed"] == 0
    assert intakes.list_intakes(store)[0]["adverse_parties"] == ["Harbor, North Housing"]
