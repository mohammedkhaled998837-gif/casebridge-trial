from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_backup_total_includes_import_markers() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # Day entities 2+3+2+1+1+1+1+4+1=16 (the paid disbursement
    # included) plus 5 applied-file markers = 21.
    assert "applied_import_files" in readme
    assert "total_rows=21" in readme


def test_settings_guide_and_readme_are_english():
    import re

    for name in ("README.md", "docs/sources-and-settings.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not re.search(r"[\u0600-\u06ff]", text)
        assert "README.ar" not in text
    assert not list((ROOT / "docs").glob("README.*.md"))
