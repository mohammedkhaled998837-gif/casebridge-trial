"""The README workday, run end to end with its sample files.

The samples carry the natural errors an ordinary spreadsheet has: a
duplicated person row, a missing household size, a date written
05/01/2026 instead of ISO, and a duplicated intake row. The day must
report each by line, import the good rows once, and finish with
reports plus a backup that restores into a fresh database.
"""

from pathlib import Path

from casebridge.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples" / "workday"
ACTOR = "Ana Ruiz"


def run(db: str, capsys, *args: str) -> tuple[int, str]:
    code = main(["--db", db, "--actor", ACTOR, "--country", "United Kingdom", *args])
    return code, capsys.readouterr().out


def test_readme_workday_end_to_end(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    code, out = run(db, capsys, "init")
    assert code == 0 and "status=ready" in out

    code, out = run(db, capsys, "csv-import", "staff", str(EXAMPLES / "staff.csv"))
    assert code == 0 and "imported=2" in out

    # Duplicate Sam Lee row skipped, Mona Ali's empty cell named.
    code, out = run(db, capsys, "csv-import", "persons", str(EXAMPLES / "persons.csv"))
    assert code == 1
    assert "imported=2" in out and "failed=2" in out
    assert "duplicate row" in out
    assert "cell 'household_size': is empty" in out

    # The user fills the missing cell and re-imports the whole file:
    # only Mona Ali is new; stored people are reported as duplicates.
    fixed_persons = tmp_path / "persons.csv"
    # Plain 1500 in the file is 1500.00 whole units (stored 150000).
    fixed_text = (
        (EXAMPLES / "persons.csv")
        .read_text(encoding="utf-8")
        .replace("Mona Ali,ar,,1500", "Mona Ali,ar,2,1500")
    )
    assert "Mona Ali,ar,2,1500" in fixed_text  # the fix really changed the file
    fixed_persons.write_text(fixed_text, encoding="utf-8")
    code, out = run(db, capsys, "csv-import", "persons", str(fixed_persons))
    assert code == 1 and "imported=1" in out and "failed=3" in out
    assert out.count("duplicate") == 3

    # The 05/01/2026 date is refused with the ISO example; the two
    # benefits rows are one intake, not two.
    code, out = run(db, capsys, "csv-import", "intakes", str(EXAMPLES / "intakes.csv"))
    assert code == 1
    assert "line 2, cell 'received_on': must be an ISO date (YYYY-MM-DD, e.g. 2026-01-05)" in out
    assert "imported=1" in out and "duplicate" in out

    # The user fixes the date in the file and re-imports: only the
    # housing intake is new, nothing already stored is duplicated.
    fixed = tmp_path / "intakes.csv"
    fixed.write_text(
        (EXAMPLES / "intakes.csv").read_text(encoding="utf-8").replace("05/01/2026", "2026-01-05"),
        encoding="utf-8",
    )
    code, out = run(db, capsys, "csv-import", "intakes", str(fixed))
    assert code == 1 and "imported=1" in out and "failed=2" in out

    code, out = run(db, capsys, "intake-list")
    assert code == 0 and out.count("summary=") == 2

    choices = tmp_path / "clinic-choices.json"
    choices.write_text(
        "{"
        '"eligibility_base_cents": 180000, "eligibility_per_person_cents": 65000,'
        ' "eligibility_borderline_percent": 125, "staff_capacity": 20,'
        ' "receipt_threshold_cents": 2500, "supervisor_threshold_cents": 50000,'
        ' "small_cell_threshold": 5, "attention_within_days": 14}',
        encoding="utf-8",
    )
    code, out = run(
        db, capsys, "intake-screen", "2", "--screener-id", "1", "--choices-file", str(choices)
    )
    assert code == 0 and "conflict_status=clear" in out
    code, out = run(
        db,
        capsys,
        "intake-accept",
        "2",
        "--title",
        "Lee housing matter",
        "--opened-on",
        "2026-01-06",
        "--lead-staff-id",
        "1",
    )
    assert code == 0 and "status=open" in out

    code, out = run(
        db,
        capsys,
        "deadline-add",
        "--matter-id",
        "1",
        "--title",
        "Reply to eviction notice",
        "--kind",
        "filing",
        "--due-on",
        "2026-01-20",
        "--owner-id",
        "1",
    )
    assert code == 0 and "status=pending" in out
    code, _ = run(db, capsys, "document-receive", "1", "--received-on", "2026-01-06")
    assert code == 0
    code, out = run(db, capsys, "document-verify", "1", "--verified-by", "1")
    assert code == 0 and "status=verified" in out
    code, out = run(
        db,
        capsys,
        "appointment-book",
        "--person-id",
        "1",
        "--staff-id",
        "1",
        "--matter-id",
        "1",
        "--starts-at",
        "2026-01-07T10:00:00+02:00",
        "--ends-at",
        "2026-01-07T11:00:00+02:00",
        "--purpose",
        "Housing advice session",
        "--max-appointment-hours",
        "4",
    )
    assert code == 0

    code, out = run(db, capsys, "report-summary")
    assert code == 0 and "matters_by_status: open=1" in out
    code, out = run(
        db, capsys, "report-attention", "--as-of", "2026-01-06", "--choices-file", str(choices)
    )
    assert code == 0 and "counts:" in out
    code, out = run(db, capsys, "csv-export", "persons", str(tmp_path / "persons-out.csv"))
    assert code == 0 and "rows=3" in out

    # End of day backup, restored into a fresh database.
    backup = tmp_path / "backup.json"
    code, out = run(db, capsys, "export", str(backup))
    assert code == 0 and "persons=3" in out and "lifts=0" not in out
    restored = str(tmp_path / "restored.db")
    code, _ = run(restored, capsys, "init")
    assert code == 0
    code, out = run(restored, capsys, "import", str(backup))
    assert code == 0 and "total_rows=" in out
    code, out = run(restored, capsys, "matter-list")
    assert code == 0 and "Lee housing matter" in out
    code, out = run(db, capsys, "health")
    assert code == 0 and "status=ok" in out and "lifts=0" not in out
