"""Docker health must not run without the user's chosen country.

The health command refuses to assume a default country, so a
container that runs it with no country configured stays unhealthy
forever. The country is a required environment variable instead:
set, health answers; missing, the container says so plainly.
"""

import json
from pathlib import Path

from casebridge.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_healthcheck_requires_country_env():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    healthcheck = dockerfile.split("HEALTHCHECK", 1)[1]
    assert "CASEBRIDGE_COUNTRY" in healthcheck
    assert '--country "$CASEBRIDGE_COUNTRY"' in healthcheck
    assert "CASEBRIDGE_COUNTRY is required" in healthcheck
    # The refusal message must reach the container log, not /dev/null.
    assert "> /dev/null" not in healthcheck


def test_compose_requires_country_env_with_clear_message():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${CASEBRIDGE_COUNTRY:?" in compose
    assert "CASEBRIDGE_COUNTRY is required" in compose
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "CASEBRIDGE_COUNTRY=" in env_example
    # No default country is pre-filled for the user.
    assert "CASEBRIDGE_COUNTRY=United Kingdom" not in env_example


def test_health_reads_country_from_environment(tmp_path, capsys, monkeypatch):
    db = str(tmp_path / "clinic.db")
    monkeypatch.setenv("CASEBRIDGE_COUNTRY", "United Kingdom")
    assert main(["--db", db, "--json", "health"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


def test_health_without_country_env_names_the_variable(tmp_path, capsys, monkeypatch):
    db = str(tmp_path / "clinic.db")
    monkeypatch.delenv("CASEBRIDGE_COUNTRY", raising=False)
    assert main(["--db", db, "--json", "health"]) == 2
    payload = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert payload["error"] == "setup_required"
    assert "CASEBRIDGE_COUNTRY" in payload["message"]
