"""The container can check database health with no national limits."""

import json
from pathlib import Path

from casebridge.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_container_health_country_is_optional():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "CMD casebridge --db /data/clinic.db health" in dockerfile
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${CASEBRIDGE_COUNTRY:-}" in compose


def test_health_reads_country_from_environment(tmp_path, capsys, monkeypatch):
    db = str(tmp_path / "clinic.db")
    monkeypatch.setenv("CASEBRIDGE_COUNTRY", "United Kingdom")
    assert main(["--db", db, "--json", "health"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


def test_health_without_country_env_names_omissions(tmp_path, capsys, monkeypatch):
    db = str(tmp_path / "clinic.db")
    monkeypatch.delenv("CASEBRIDGE_COUNTRY", raising=False)
    assert main(["--db", db, "--json", "health"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "oil_bund_percent" in payload["omitted_limits"]
    assert "fuel_tank_bund_inadequate" not in payload
