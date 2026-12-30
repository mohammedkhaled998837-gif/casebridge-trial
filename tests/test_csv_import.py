"""CSV import: per-row savepoints, header validation, partial results."""

import json
import os
import stat

import pytest
from conftest import ACTOR

from casebridge import csv_import, intakes
from casebridge.cli import main
from casebridge.errors import ValidationError

PERSONS_CSV = """full_name,language,household_size,monthly_income_cents,contact
Sam Lee,en,3,2100,sam@example.org
Bad Row,en,not-a-number,1000,
María Díaz,es,2,1500,
,fr,1,50000,
Jo Kim,ko,1,900,jo@example.org
"""


def test_partial_import_commits_good_rows_and_reports_bad(clinic):
    store = clinic["store"]
    result = csv_import.import_csv_text(store, ACTOR, "persons", PERSONS_CSV)
    assert result["imported"] == 3
    assert result["failed"] == 2
    assert result["partial"] is True
    lines = {failure["line"]: failure for failure in result["failures"]}
    assert lines[3]["error_code"] == "validation_error"
    assert "household_size" in lines[3]["message"]
    assert lines[5]["error_code"] == "validation_error"
    names = [p["full_name"] for p in intakes.list_persons(store)]
    assert names == ["Jo Kim", "María Díaz", "Sam Lee"]


def test_failed_row_rolls_back_only_itself(clinic):
    store = clinic["store"]
    text = (
        "person_id,issue_area,summary,received_on,urgency,adverse_parties\n"
        "999,housing,Ghost person,2026-01-05,normal,\n"
    )
    # Seed a real person first, then a mixed intake file.
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Real Person",
        language="en",
        household_size=2,
        monthly_income_cents=100_000,
    )
    text += f"{person['id']},housing,Real intake,2026-01-05,high,Harbor Properties; City Bank\n"
    result = csv_import.import_csv_text(store, ACTOR, "intakes", text)
    assert result["imported"] == 1
    assert result["failed"] == 1
    assert result["failures"][0]["line"] == 2
    intake = intakes.list_intakes(store)[0]
    assert intake["urgency"] == "high"
    assert intake["adverse_parties"] == ["Harbor Properties", "City Bank"]


def test_header_validation_rejects_whole_file(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError, match="line 1 \\(header\\): unknown column"):
        csv_import.import_csv_text(
            store,
            ACTOR,
            "persons",
            "full_name,language,household_size,monthly_income_cents,shoe_size\nSam,en,3,100,9\n",
        )
    with pytest.raises(ValidationError, match="line 1 \\(header\\): missing column"):
        csv_import.import_csv_text(store, ACTOR, "persons", "full_name,language\nSam,en\n")
    with pytest.raises(ValidationError, match="column name appears twice"):
        csv_import.import_csv_text(
            store,
            ACTOR,
            "persons",
            "full_name,full_name,language,household_size,monthly_income_cents\nSam,Sam,en,3,100\n",
        )
    with pytest.raises(ValidationError, match="csv entity must be one of"):
        csv_import.import_csv_text(store, ACTOR, "matters", "a,b\n1,2\n")
    assert intakes.list_persons(store) == []


def test_staff_import_semicolon_languages_and_capacity_is_clinic_choice(clinic):
    store = clinic["store"]
    text = (
        "name,role,languages,capacity\n"
        "Pat Chen,paralegal,en;zh,10\n"
        "Robin Fox,coordinator,en,\n"
        "Bad Role,wizard,en,5\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "staff", text)
    # Robin Fox has no capacity: the clinic must choose it, so the
    # row is reported instead of inventing a default capacity.
    assert result["imported"] == 1
    assert result["failed"] == 2
    assert "cell 'capacity': is empty" in result["failures"][0]["message"]
    staff = {s["name"]: s for s in intakes.list_staff(store)}
    assert staff["Pat Chen"]["languages"] == "en,zh"
    assert "Robin Fox" not in staff


def test_blank_lines_and_extra_fields(clinic):
    store = clinic["store"]
    text = (
        "full_name,language,household_size,monthly_income_cents\n"
        "\n"
        "Sam Lee,en,3,2100\n"
        "Too Many,en,3,2100,surprise\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 1
    assert result["failed"] == 1
    assert result["failures"][0]["line"] == 4
    assert "extra field" in result["failures"][0]["message"]


def test_csv_export_round_trip_and_permissions(clinic, tmp_path):
    store = clinic["store"]
    csv_import.import_csv_text(store, ACTOR, "persons", PERSONS_CSV)
    text = csv_import.export_csv_text(store, "persons")
    assert text.splitlines()[0].startswith("id,full_name,language")
    assert "Sam Lee" in text
    target = tmp_path / "persons.csv"
    result = csv_import.write_csv_export(store, "persons", target)
    assert result["rows"] == 3
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600
    with pytest.raises(ValidationError, match="csv entity"):
        csv_import.export_csv_text(store, "audit_log")


def test_cli_csv_import_partial_exit_code(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    csv_path = tmp_path / "persons.csv"
    csv_path.write_text(PERSONS_CSV, encoding="utf-8")
    assert main(["--db", db, "--actor", ACTOR, "init"]) == 0
    capsys.readouterr()
    exit_code = main(
        ["--db", db, "--actor", ACTOR, "--json", "csv-import", "persons", str(csv_path)]
    )
    assert exit_code == 1  # partial: good rows in, failures reported
    payload = json.loads(capsys.readouterr().out)
    assert payload["imported"] == 3
    assert payload["failed"] == 2
    # A clean file exits 0.
    clean = tmp_path / "clean.csv"
    clean.write_text(
        "full_name,language,household_size,monthly_income_cents\nAna Ruiz,es,4,1800\n",
        encoding="utf-8",
    )
    assert main(["--db", db, "--actor", ACTOR, "--json", "csv-import", "persons", str(clean)]) == 0
    capsys.readouterr()
    out_path = tmp_path / "out.csv"
    assert main(["--db", db, "--json", "csv-export", "persons", str(out_path)]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == 4


def test_partners_csv_import_export(clinic):
    from casebridge import csv_import

    store = clinic["store"]
    text = (
        "organisation,contact,issue_areas,response_target_days\n"
        "Housing Alliance,intake@example.org,housing;benefits,7\n"
        "Housing Alliance,,housing,7\n"
        "Bad Target,,housing,soon\n"
    )
    result = csv_import.import_csv_text(store, "coordinator", "partners", text)
    assert result["imported"] == 1
    assert result["failed"] == 2
    assert [f["line"] for f in result["failures"]] == [3, 4]
    exported = csv_import.export_csv_text(store, "partners")
    assert "Housing Alliance" in exported
    assert "benefits,housing" in exported


def test_volunteer_and_programme_csv(clinic):
    store = clinic["store"]
    result = csv_import.import_csv_text(
        store,
        ACTOR,
        "volunteers",
        "full_name,applied_on,languages,skills,source\n"
        "Vera Vol,2026-01-02,en;es,housing;benefits,fair\n"
        "Vera Vol,2026-01-03,en,housing,fair\n",
    )
    assert result["imported"] == 1
    assert result["partial"] is True
    assert result["failures"][0]["line"] == 3
    programmes = csv_import.import_csv_text(
        store, ACTOR, "programmes", "name,issue_area\nHousing Clinic,housing\n"
    )
    assert programmes["imported"] == 1
    exported = csv_import.export_csv_text(store, "volunteers")
    assert "Vera Vol" in exported and "benefits,housing" in exported
    assert "Housing Clinic" in csv_import.export_csv_text(store, "programmes")


def test_locations_and_board_members_csv(clinic):
    from casebridge import csv_import

    store = clinic["store"]
    result = csv_import.import_csv_text(
        store,
        ACTOR,
        "locations",
        "name,area,capacity,step_free\nRiverside Hall,North,30,yes\nLibrary,South,10,no\n",
    )
    assert result["imported"] == 2 and not result["partial"]
    exported = csv_import.export_csv_text(store, "locations")
    assert "Riverside Hall" in exported
    result = csv_import.import_csv_text(
        store,
        ACTOR,
        "board_members",
        "full_name,appointed_on,role\nPat Chair,2025-01-01,chair\nUma Trustee,2025-01-01,trustee\n",
    )
    assert result["imported"] == 2
    assert "Pat Chair" in csv_import.export_csv_text(store, "board_members")
    assert csv_import.export_csv_text(store, "decisions").startswith("id,meeting_id")
    assert csv_import.export_csv_text(store, "qa_actions").startswith("id,review_id")


def test_caseload_credentials_register_exports(clinic):
    from casebridge import interpreter_qa, partners, partnerships

    store = clinic["store"]
    interpreter_qa.add_credential(
        store, ACTOR, interpreter_id=clinic["interpreter"]["id"], reference="DPSI-1"
    )
    partner = partners.add_partner(
        store, ACTOR, organisation="Alliance", issue_areas="housing", response_target_days=7
    )
    mou = partnerships.create_mou(
        store, ACTOR, partner_id=partner["id"], title="MOU", starts_on="2026-01-01"
    )
    partnerships.add_commitment(store, ACTOR, mou_id=mou["id"], title="Monthly review")
    assert "DPSI-1" in csv_import.export_csv_text(store, "credentials")
    assert "MOU" in csv_import.export_csv_text(store, "mous")
    assert "Monthly review" in csv_import.export_csv_text(store, "commitments")


def test_cli_csv_choices_derive_from_registries():
    from casebridge.cli_parser import build_parser
    from casebridge.csv_exports import CLI_EXPORT_ENTITIES, EXPORT_QUERIES
    from casebridge.observability_tables import COUNTED_TABLES

    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    import_choices = sub.choices["csv-import"]._actions[1].choices
    export_choices = sub.choices["csv-export"]._actions[1].choices
    assert tuple(import_choices) == tuple(csv_import.CSV_SCHEMAS)
    assert tuple(export_choices) == CLI_EXPORT_ENTITIES
    assert list(CLI_EXPORT_ENTITIES) == list(EXPORT_QUERIES)[: len(CLI_EXPORT_ENTITIES)]
    assert len(set(COUNTED_TABLES)) == len(COUNTED_TABLES)


def test_duplicate_rows_are_reported_and_skipped(clinic):
    store = clinic["store"]
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        "Sam Lee,en,3,2100,sam@example.org\n"
        "Sam Lee,en,4,220000,other@example.org\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 2
    assert result["failed"] == 1
    assert result["failures"][0]["line"] == 3
    assert "duplicate row" in result["failures"][0]["message"]
    # Re-importing the same file creates nobody new: both contacted
    # rows match stored records and the repeated row is exact.
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert len(intakes.list_persons(store)) == 2


def test_duplicate_staff_and_intake_rows_are_skipped(clinic):
    store = clinic["store"]
    staff = "name,role,languages,capacity\nPat Chen,attorney,en;es,20\n"
    assert csv_import.import_csv_text(store, ACTOR, "staff", staff)["imported"] == 1
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, ACTOR, "staff", staff)
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Jo Kim",
        language="ko",
        household_size=1,
        monthly_income_cents=90_000,
    )
    intake = (
        "person_id,issue_area,summary,received_on,adverse_parties\n"
        f"{person['id']},housing,Eviction notice,2026-01-05,Harbor Housing\n"
        f"{person['id']},housing,Eviction notice,2026-01-05,Harbor Housing\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "intakes", intake)
    assert result["imported"] == 1
    assert result["failed"] == 1
    assert "duplicate" in result["failures"][0]["message"]
    assert len(intakes.list_intakes(store)) == 1


def test_empty_required_cell_names_the_missing_field(clinic):
    store = clinic["store"]
    text = "full_name,language,household_size,monthly_income_cents\nMona Ali,ar,,1500\n"
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["failed"] == 1
    assert result["failures"][0]["message"] == (
        "line 2, cell 'household_size': is empty; write a value in this cell"
    )


def test_date_and_datetime_errors_show_an_example():
    from casebridge import validation

    with pytest.raises(ValidationError, match=r"e\.g\. 2026-01-05"):
        validation.parse_date("05/01/2026", "received_on")
    with pytest.raises(ValidationError, match=r"timezone offset.*e\.g\. 2026-01-07T10:00:00"):
        validation.parse_datetime("2026-01-07 10:00", "starts_at")


def test_text_render_shows_only_nonzero_counts_but_json_keeps_all():
    from casebridge.cli import _render

    value = {"counts": {"persons": 3, "matters": 1, "grants": 0, "lifts": 0}}
    text = _render(value, False)
    assert text == "counts: persons=3  matters=1"
    assert '"grants": 0' in _render(value, True)
    assert _render({"counts": {"grants": 0}}, False) == "counts: (none)"
    # Non-count maps keep every entry, zeros included.
    assert _render({"detail": {"a": 0, "b": "x"}}, False) == "detail: a=0  b=x"


def test_arabic_names_are_not_all_the_same_person(clinic):
    store = clinic["store"]
    # Different Arabic names, same household/income, no contact:
    # both are real different people and both must import.
    text = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "منى علي,ar,2,1500,\n"
        "سارة حسن,ar,2,1500,\n"
        "ليلى عمر,ar,3,1800,family@example.org\n"
        "هدى سامي,ar,4,190000,family@example.org\n"
    )
    result = csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert result["imported"] == 4
    assert result["failed"] == 0
    # Re-importing the same Arabic rows is still a true duplicate.
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_text(store, ACTOR, "persons", text)
    assert len(intakes.list_persons(store)) == 4


def test_six_checks_encoding_semicolon_all_wrong_and_file_id(clinic, tmp_path):
    store = clinic["store"]
    # 1: Windows-1256 Arabic Excel file: refused without choice,
    # read correctly with the user's explicit choice.
    arabic = "full_name,language,household_size,monthly_income_cents,contact\nمنى علي,ar,2,1500,\n"
    path = tmp_path / "persons1256.csv"
    path.write_bytes(arabic.encode("windows-1256"))
    with pytest.raises(ValidationError, match="Windows-1256"):
        csv_import.import_csv_file(store, ACTOR, "persons", path)
    result = csv_import.import_csv_file(store, ACTOR, "persons", path, encoding="windows-1256")
    assert result["imported"] == 1 and result["applied"] is True and result["file_id"]
    assert intakes.list_persons(store)[0]["full_name"] == "منى علي"
    # 2: the same file again is rejected by its file_id.
    with pytest.raises(ValidationError, match="already applied"):
        csv_import.import_csv_file(store, ACTOR, "persons", path, encoding="windows-1256")
    # 6: semicolon export reads as columns.
    semi = "full_name;language;household_size;monthly_income_cents\nJo Kim;ko;1;900\n"
    assert csv_import.import_csv_text(store, ACTOR, "persons", semi)["imported"] == 1
    # 5: an all-wrong file is plainly not applied; 3: empty cell
    # is an error naming the field, never filled by the program.
    wrong = "full_name,language,household_size,monthly_income_cents\nMona,ar,,1500\n"
    result = csv_import.import_csv_text(store, ACTOR, "persons", wrong)
    assert result["imported"] == 0 and result["applied"] is False
    assert "not applied" in result["message"]
    assert result["failures"][0]["line"] == 2
    assert "cell 'household_size': is empty" in result["failures"][0]["message"]


def test_partner_response_target_is_clinic_choice_never_invented(clinic, tmp_path):
    store = clinic["store"]
    # Empty cell: named line failure, nothing imported, no 14 invented.
    empty = "organisation,issue_areas,response_target_days\nEmpty Cell Org,housing,\n"
    result = csv_import.import_csv_text(store, ACTOR, "partners", empty)
    assert result["imported"] == 0 and result["applied"] is False
    assert result["failures"][0]["line"] == 2
    assert "cell 'response_target_days': is empty" in result["failures"][0]["message"]
    # Missing column: whole file refused, column named.
    with pytest.raises(ValidationError, match="missing column.*response_target_days"):
        csv_import.import_csv_text(
            store, ACTOR, "partners", "organisation,issue_areas\nNo Column Org,housing\n"
        )
    # CLI without the clinic's target: refused, nothing stored.
    # Same database the clinic fixture seeded (Ana Ruiz is active staff).
    db = str(tmp_path / "clinic.db")
    with pytest.raises(SystemExit) as excinfo:
        main(
            [
                "--db",
                db,
                "--actor",
                "Ana Ruiz",
                "--country",
                "United Kingdom",
                "partner-add",
                "--organisation",
                "No Target Org",
                "--issues",
                "housing",
            ]
        )
    assert excinfo.value.code == 2
    # With the clinic's own target it stores exactly that number.
    assert (
        main(
            [
                "--db",
                db,
                "--actor",
                "Ana Ruiz",
                "--country",
                "United Kingdom",
                "partner-add",
                "--organisation",
                "Chosen Target Org",
                "--issues",
                "housing",
                "--response-target-days",
                "7",
            ]
        )
        == 0
    )
