from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_backup_total_includes_import_markers() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    arabic = (ROOT / "docs" / "README.ar.md").read_text(encoding="utf-8")
    # Day entities 2+3+2+1+1+1+1+4+1=16 (the paid disbursement
    # included) plus 5 applied-file markers = 21.
    assert "applied_import_files" in readme
    assert "total_rows=21" in readme
    assert "applied_import_files" in arabic
    assert "total_rows=21" in arabic
