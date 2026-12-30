"""Country settings are sourced; user choices are never invented.

And an ordinary erroneous file reports each mistake by line while
good rows survive once: missing cell, empty required cell,
duplicate row, extra cells, alternate date format.
"""

import re
from datetime import date

import pytest

from casebridge import import_files, settings
from casebridge.errors import ValidationError


def test_united_kingdom_settings_carry_their_sources():
    uk = settings.country_settings("United Kingdom")
    assert uk.daily_rest_minutes == 11 * 60
    assert uk.hot_water_stored_min_c == 60
    assert uk.cold_water_below_c == 20
    assert uk.co2_action_ppm == 1500
    assert uk.oil_bund_percent == 110
    links = uk.source_links()
    assert set(links) == set(uk.source_keys)
    assert all(link.startswith("https://") for link in links.values())


def test_unknown_country_is_refused_not_guessed():
    with pytest.raises(ValidationError, match="instead of reusing another country"):
        settings.country_settings("Egypt")


def test_user_choices_have_no_invented_defaults():
    with pytest.raises(TypeError):
        settings.UserChoiceSettings()  # type: ignore[call-arg]
    choices = settings.UserChoiceSettings(
        eligibility_base_cents=180_000,
        eligibility_per_person_cents=65_000,
        eligibility_borderline_percent=125,
        staff_capacity=20,
        receipt_threshold_cents=2500,
        supervisor_threshold_cents=50_000,
        small_cell_threshold=5,
        attention_within_days=14,
    )
    # Hand-checked: 180000 + 65000 * (3 - 1) = 310000.
    assert choices.eligibility_limit_cents(3) == 310_000
    with pytest.raises(ValidationError, match="does not invent"):
        settings.UserChoiceSettings(
            eligibility_base_cents=0,
            eligibility_per_person_cents=65_000,
            eligibility_borderline_percent=125,
            staff_capacity=20,
            receipt_threshold_cents=2500,
            supervisor_threshold_cents=50_000,
            small_cell_threshold=5,
            attention_within_days=14,
        )


PERSONS = """full_name,language,household_size,monthly_income_cents,contact
Sam Lee,en,3,2100,sam@example.org
Sam Lee,en,3,2100,sam@example.org
Mona Ali,ar,,1500,mona@example.org
Youssef Nabil,ar,5
Nour Adel,ar,2,900,nour@example.org,extra
"""


def test_erroneous_file_reports_each_line_and_keeps_good_rows_once():
    good, problems = import_files.read_csv_rows(
        PERSONS,
        required=("full_name", "language", "household_size", "monthly_income_cents"),
        optional=("contact",),
    )
    assert [row.line for row in good] == [2]
    assert good[0].cells["full_name"] == "Sam Lee"
    by_line = {problem.line: problem.message for problem in problems}
    assert "duplicate of line 2" in by_line[3]
    assert "household_size" in by_line[4] and "empty" in by_line[4]
    assert "cell 'monthly_income_cents' is missing" in by_line[5]
    assert "extra cell" in by_line[6]


def test_header_mismatch_stops_the_file_before_any_row():
    with pytest.raises(ValidationError, match="missing column"):
        import_files.read_csv_rows("name,language\nSam,en\n", required=("full_name", "language"))


def test_alternate_date_format_is_refused_with_the_iso_example():
    assert import_files.parse_day_cell("2026-01-05", "received_on", 2) == date(2026, 1, 5)
    with pytest.raises(ValidationError, match="2026-01-05"):
        import_files.parse_day_cell("05/01/2026", "received_on", 2)


def test_bom_and_spaced_headers_and_blank_lines():
    text = "\ufeff full_name , language \nSam Lee,en\n\n,\nMona Ali,ar\n\n\n"
    good, problems = import_files.read_csv_rows(text, required=("full_name", "language"))
    assert [row.line for row in good] == [2, 5]
    by_line = {p.line: p.message for p in problems}
    assert "blank line inside the file" in by_line[3]
    assert "every cell is empty" in by_line[4] and "'full_name'" in by_line[4]
    assert 6 not in by_line and 7 not in by_line  # trailing blanks ignored


def test_extra_header_column_stops_the_file():
    with pytest.raises(ValidationError, match="unknown column"):
        import_files.read_csv_rows(
            "full_name,language,nickname\nSam,en,Sammy\n", required=("full_name", "language")
        )


def test_quoted_commas_newlines_crlf_and_physical_line_numbers():
    text = 'full_name,note\r\n"Lee, Sam","first\r\nsecond"\r\nMona Ali,ok\r\nMona Ali,ok\r\n'
    good, problems = import_files.read_csv_rows(text, required=("full_name",), optional=("note",))
    assert good[0].cells == {"full_name": "Lee, Sam", "note": "first\r\nsecond"}
    # Mona is on physical line 4 (the quoted note spans lines 2-3),
    # so her duplicate is line 5, not row-count line 4.
    assert [row.line for row in good] == [2, 4]
    assert "duplicate of line 4" in problems[0].message and problems[0].line == 5


def test_unclosed_quote_stops_file_instead_of_swallowing_rows():
    with pytest.raises(ValidationError, match="unclosed quote"):
        import_files.read_csv_rows(
            'full_name,note\nSam,"never ends\nMona,ok\n',
            required=("full_name",),
            optional=("note",),
        )


def test_trailing_comma_and_duplicate_header_are_named():
    good, problems = import_files.read_csv_rows(
        "full_name,language\nSam,en,\n", required=("full_name", "language")
    )
    assert good == [] and "trailing comma" in problems[0].message
    with pytest.raises(ValidationError, match="empty column name"):
        import_files.read_csv_rows("full_name,language,\nSam,en,x\n", required=("full_name",))
    with pytest.raises(ValidationError, match="appears twice"):
        import_files.read_csv_rows("full_name,full_name\nSam,Sam\n", required=("full_name",))


def test_very_long_cell_imports_whole_not_truncated():
    note = "x" * 200_000
    good, problems = import_files.read_csv_rows(
        f"full_name,note\nSam,{note}\n", required=("full_name",), optional=("note",)
    )
    assert problems == [] and good[0].cells["note"] == note


def test_missing_choices_message_names_each_field_in_english():
    data = {"staff_capacity": 20}
    missing = settings.missing_choice_fields(data)
    assert "staff_capacity" not in missing and len(missing) == 7
    message = settings.missing_choices_message(data)
    for name in missing:
        assert name in message
    assert "missing clinic choices" in message
    assert "shape example only" in message
    assert "does not invent" in message
    assert settings.missing_choices_message(dict(settings.CHOICE_EXAMPLES)) == ""
    assert settings.missing_choice_fields("not a dict") == settings.CHOICE_FIELDS
    assert set(settings.CHOICE_GUIDE) == set(settings.CHOICE_EXAMPLES)


def test_require_choice_never_invents_a_default():
    import pytest

    from casebridge.errors import ValidationError

    choices = settings.UserChoiceSettings(**settings.CHOICE_EXAMPLES)
    assert settings.require_choice(choices, "small_cell_threshold") == 5
    with pytest.raises(ValidationError, match="does not invent"):
        settings.require_choice(None, "small_cell_threshold")
    with pytest.raises(ValidationError, match="unknown clinic choice"):
        settings.require_choice(choices, "small_cell_threshol")


def test_choices_readiness_summary_plain_english():
    ready = settings.choices_readiness_summary(dict(settings.CHOICE_EXAMPLES))
    assert "clinic choices ready" in ready
    bad = dict(settings.CHOICE_EXAMPLES)
    del bad["staff_capacity"]
    bad["staff_capactiy"] = 20
    bad["small_cell_threshold"] = 0
    bad["eligibility_borderline_percent"] = 90
    summary = settings.choices_readiness_summary(bad)
    assert "clinic choices not ready" in summary
    for name in ("staff_capacity", "staff_capactiy", "small_cell_threshold"):
        assert name in summary
    assert "eligibility_borderline_percent" in summary
    assert "not ready" in settings.choices_readiness_summary([1, 2])


def test_windows1256_arabic_csv_needs_explicit_encoding_choice():
    raw = "full_name,household_size\nسارة علي,3\n".encode("cp1256")
    # No silent success and no lost Arabic: without a user choice it refuses.
    with pytest.raises(ValidationError, match="Windows-1256|encoding"):
        import_files.decode_csv_bytes(raw)
    text = import_files.decode_csv_bytes(raw, encoding="windows-1256")
    good, problems = import_files.read_csv_rows(text, ("full_name", "household_size"))
    assert problems == []
    assert good[0].cells["full_name"] == "سارة علي"


def test_utf8_csv_decodes_without_choice_and_bad_bytes_refused():
    raw = "full_name\nسارة علي\n".encode()
    assert "سارة علي" in import_files.decode_csv_bytes(raw)
    with pytest.raises(ValidationError, match="encoding"):
        import_files.decode_csv_bytes(b"full_name\n\xff\xfe bad\n", encoding="utf-8")


def test_whitespace_only_required_cell_is_empty_error_by_line():
    good, problems = import_files.read_csv_rows(
        "full_name,household_size\nSam Lee,   \n", ("full_name", "household_size")
    )
    assert good == []
    assert problems[0].line == 2
    assert "household_size" in problems[0].message and "empty" in problems[0].message


def test_semicolon_file_is_read_as_columns():
    good, problems = import_files.read_csv_rows(
        "full_name;household_size\nSam Lee;3\n", ("full_name", "household_size")
    )
    assert problems == []
    assert good[0].cells == {"full_name": "Sam Lee", "household_size": "3"}


def test_all_wrong_empty_cells_named_all_and_not_applied() -> None:
    good, problems = import_files.read_csv_rows(
        "full_name,household_size,language\n,,\nSam Lee,,\n",
        ("full_name", "household_size", "language"),
    )
    assert good == []
    assert [p.line for p in problems] == [2, 3]
    assert "every cell is empty" in problems[0].message
    for field in ("household_size", "language"):
        assert field in problems[1].message
    outcome = import_files.import_outcome_summary(len(good), len(problems))
    assert outcome.startswith("not applied: nothing entered (imported=0, failed=2)")


def test_breaker_large_and_other_program_preview(tmp_path) -> None:
    """Breaker: 10k-row preview, Windows-1256, LibreOffice semicolon.

    Hand total: incomes 100..1,000,000 step 100 sum to
    100 * 10000*10001/2 = 5,000,500,000 cents over 10,000 rows.
    """
    import shutil
    from pathlib import Path

    from casebridge.screen import Screen

    choices = tmp_path / "choices.json"
    shutil.copy(Path("examples/workday/clinic-choices.json"), choices)
    screen = Screen(str(tmp_path / "c.db"), str(choices))
    rows = ["full_name,language,household_size,monthly_income_cents,contact"]
    rows += [f"Person {i},en,2,{i * 100},p{i}@example.org" for i in range(1, 10001)]
    assert sum(i * 100 for i in range(1, 10001)) == 5_000_500_000
    out = screen.handle("/import-preview", {"token": screen.token, "text": "\n".join(rows)})
    assert out.startswith("preview: 10000 data rows") and "errors: none" in out
    arabic = (
        "full_name,language,household_size,monthly_income_cents,contact\n"
        "سارة علي,ar,3,1500,sara@example.org\n"
    )
    form_text = arabic.encode("cp1256").decode("utf-8", "surrogateescape")
    out = screen.handle(
        "/import-preview", {"token": screen.token, "text": form_text, "encoding": "windows-1256"}
    )
    assert "سارة علي" in out and "errors: none" in out
    semi = (
        "\ufefffull_name;language;household_size;monthly_income_cents;contact\r\n"
        '"Ali; Sam";en;2;1000;ali@example.org\r\n'
        "Mona Ali;ar;4;1200;mona@example.org\r\n"
    )
    out = screen.handle("/import-preview", {"token": screen.token, "text": semi})
    assert out.startswith("preview: 2 data rows") and "Ali; Sam" in out
    pid = re.search(r"preview_id=([\w-]+)", out).group(1)
    out = screen.handle("/import-apply", {"token": screen.token, "preview_id": pid})
    assert "imported=2" in out and "failed=0" in out
