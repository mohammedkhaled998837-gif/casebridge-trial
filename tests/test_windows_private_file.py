"""Windows Python 3.10-3.12 has no os.fchmod (added in 3.13).

csv-export and export must still run end to end there; deleting the
attribute reproduces that platform on any host.
"""

import json
import os

from casebridge.cli import main


def _run(db, *argv):
    return main(["--db", str(db), "--actor", "Ana Ruiz", *argv])


def test_exports_run_without_os_fchmod(tmp_path, monkeypatch):
    db = tmp_path / "clinic.db"
    assert _run(db, "init") == 0
    assert (
        _run(
            db,
            "staff-add",
            "--name",
            "Ana Ruiz",
            "--role",
            "attorney",
            "--languages",
            "en",
            "--capacity",
            "20",
        )
        == 0
    )
    assert (
        _run(
            db,
            "person-add",
            "--name",
            "Sam Lee",
            "--language",
            "en",
            "--household-size",
            "3",
            "--monthly-income-cents",
            "2100",
        )
        == 0
    )

    # From here the platform looks like Windows Python < 3.13.
    monkeypatch.delattr(os, "fchmod", raising=False)
    assert not hasattr(os, "fchmod")

    csv_path = tmp_path / "persons.csv"
    assert _run(db, "csv-export", "persons", str(csv_path)) == 0
    assert "Sam Lee" in csv_path.read_text(encoding="utf-8")

    backup_path = tmp_path / "backup.json"
    assert _run(db, "export", str(backup_path)) == 0
    bundle = json.loads(backup_path.read_text(encoding="utf-8"))
    assert bundle["format"] == "casebridge-export"
    assert len(bundle["tables"]["persons"]) == 1
