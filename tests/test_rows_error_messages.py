"""Row failure messages plainly name the line and the cell to fix."""

from conftest import ACTOR

from casebridge import csv_import


def test_empty_cell_message_names_line_and_cell_plainly(clinic):
    store = clinic["store"]
    text = "full_name,language,household_size,monthly_income_cents\nMona Ali,ar,,1500\n"
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 0
    assert result["failures"][0]["line"] == 2
    assert result["failures"][0]["message"] == (
        "line 2, cell 'household_size': is empty; write a value in this cell"
    )


def test_bad_number_and_empty_name_messages_are_plain(clinic):
    store = clinic["store"]
    text = "name,role,languages,capacity\nPat Chen,attorney,en,x\n,attorney,en,10\n"
    result = csv_import.import_csv_text(store, ACTOR, "staff", text)
    messages = [failure["message"] for failure in result["failures"]]
    assert messages == [
        "line 2, cell 'capacity': write a whole number, not 'x'",
        "line 3, cell 'name': is empty; write a value in this cell",
    ]
    assert all("non-blank" not in message for message in messages)


def test_duplicate_and_extra_field_messages_name_the_line(clinic):
    store = clinic["store"]
    text = (
        "full_name,language,household_size,monthly_income_cents\n"
        "Jo Kim,ko,1,900\n"
        "Jo Kim,ko,1,900\n"
        "Ana Ruiz,es,2,1000,surprise\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    messages = [failure["message"] for failure in result["failures"]]
    assert messages[0].startswith("line 3: duplicate row: identical to line 2")
    assert messages[1].startswith("line 4: row has 1 extra field")
