"""Person/case picker: choose by name on screen, never type a bare ID."""

import re

from casebridge.screen import Screen


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "picker.db"), str(choices))
    token = screen.token
    screen.handle(
        "/staff", {"token": token, "name": "Ana Ruiz", "role": "attorney", "languages": "en,ar"}
    )
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        "منى علي,ar,2,1500,mona@example.org\n"
    )
    screen.handle("/import-preview", {"token": token, "text": text})
    applied = screen.handle("/import-apply", {"token": token})
    assert "imported=2" in applied
    return screen


def _option_value(page, select_name, label_part):
    select = re.search(rf'<select name="{select_name}"[^>]*>(.*?)</select>', page, flags=re.S)
    assert select, f"no select named {select_name}"
    for value, label in re.findall(
        r'<option value="([^"]*)"[^>]*>([^<]*)</option>', select.group(1)
    ):
        if label_part in label:
            return value
    raise AssertionError(f"no option containing {label_part!r} in {select_name}")


def test_person_and_case_pickers_search_by_name_and_post(tmp_path):
    screen = _screen(tmp_path)
    token = screen.token
    page = screen.page()
    # No typed bare IDs for person/case anywhere on the page.
    assert '<input name="person_id"' not in page
    assert '<input name="matter_id"' not in page
    # Search-by-name boxes filter the pickers.
    assert 'name="person_id_search"' in page
    assert 'name="matter_id_search"' in page
    assert "pickerFilter" in page
    sam = _option_value(page, "person_id", "Sam Lee")
    mona = _option_value(page, "person_id", "منى علي")
    assert sam != mona and sam.isdigit() and mona.isdigit()

    # POST intake with the picked person (search text rides along, ignored).
    intake = screen.handle(
        "/intake",
        {
            "token": token,
            "person_id": sam,
            "person_id_search": "Sam",
            "issue_area": "housing",
            "summary": "Eviction notice",
            "received_on": "2026-01-05",
        },
    )
    assert "intake id=1" in intake
    screen.handle("/screen", {"token": token, "intake_id": "1", "screener_id": "1"})
    matter = screen.handle(
        "/accept",
        {
            "token": token,
            "intake_id": "1",
            "title": "Housing case",
            "opened_on": "2026-01-06",
            "lead_staff_id": "1",
        },
    )
    assert "matter id=1" in matter

    # Case picker labels the matter by title and person name.
    page = screen.page()
    picked = _option_value(page, "matter_id", "Housing case")
    assert "Sam Lee" in page
    deadline = screen.handle(
        "/deadline",
        {
            "token": token,
            "matter_id": picked,
            "matter_id_search": "Housing",
            "title": "File defence",
            "due_on": "2026-01-20",
            "owner_id": "1",
        },
    )
    assert "deadline id=1" in deadline
    screen.store.close()


def test_optional_pickers_keep_empty_choice_and_empty_clinic_says_so(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    screen = Screen(str(tmp_path / "empty.db"), str(choices))
    page = screen.page()
    assert '<input name="person_id"' not in page
    assert '<input name="matter_id"' not in page
    assert "No people yet" in page
    assert "No cases yet" in page
    # Optional person/case pickers still offer the empty choice.
    assert _option_value(page, "person_id", "No person") == ""
    assert _option_value(page, "matter_id", "No case") == ""
    screen.store.close()
