"""Documentation guards: documented commands and ops files stay real."""

from pathlib import Path

from casebridge.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]

DOCUMENTED_COMMANDS = {
    "init",
    "health",
    "status",
    "metrics",
    "audit-list",
    "staff-add",
    "staff-list",
    "staff-deactivate",
    "interpreter-add",
    "interpreter-list",
    "person-add",
    "person-list",
    "intake-add",
    "intake-list",
    "intake-show",
    "intake-screen",
    "intake-accept",
    "intake-decline",
    "waitlist-add",
    "waitlist-list",
    "waitlist-offer-next",
    "waitlist-expire-offers",
    "waitlist-accept",
    "waitlist-remove",
    "report-waitlist",
    "matter-list",
    "matter-show",
    "matter-assign",
    "matter-priority",
    "matter-hold",
    "matter-resume",
    "matter-close",
    "deadline-add",
    "deadline-list",
    "deadline-resolve",
    "deadline-rule-add",
    "deadline-rule-list",
    "deadline-rule-show",
    "deadline-rule-pause",
    "deadline-rule-resume",
    "deadline-rule-end",
    "deadline-generate",
    "deadline-chain",
    "document-list",
    "document-add",
    "document-receive",
    "document-verify",
    "document-waive",
    "appointment-book",
    "appointment-list",
    "appointment-resolve",
    "referral-add",
    "referral-list",
    "referral-update",
    "report-summary",
    "report-caseload",
    "report-deadlines",
    "report-funnel",
    "report-interpreters",
    "report-referrals",
    "export",
    "import",
    "csv-import",
    "csv-export",
}


def _parser_commands():
    parser = build_parser()
    for action in parser._actions:  # noqa: SLF001 - argparse has no public API
        choices = getattr(action, "choices", None)
        if choices:
            return set(choices)
    return set()


def test_every_documented_command_exists():
    assert DOCUMENTED_COMMANDS <= _parser_commands()


def test_every_command_is_documented():
    commands_doc = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    for command in sorted(_parser_commands()):
        assert command in commands_doc, f"{command} missing from docs/commands.md"


def test_readme_has_onboarding_sections():
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    for section in (
        "install",
        "usage",
        "environment",
        "architecture",
        "deploy",
        "development",
        "contributing",
        "api",
    ):
        assert section in readme


def test_ops_files_present_and_consistent():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "HEALTHCHECK" in dockerfile
    assert "USER casebridge" in dockerfile
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "casebridge-data" in compose
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "CASEBRIDGE_LOG_LEVEL" in env_example
    dependabot = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert "pip" in dependabot and "github-actions" in dependabot
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for gate in ("pytest", "ruff", "mypy", "pip-audit", "cov-fail-under"):
        assert gate in ci
    assert (ROOT / "uv.lock").exists()
    assert (ROOT / "requirements-dev.txt").exists()
    assert (ROOT / "CONTRIBUTING.md").exists()
    assert (ROOT / "LICENSE").exists()


def test_readme_quickstart_separate_db_and_screening_states():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quickstart = readme.split("## Quick start", 1)[1].split("## ", 1)[0]
    assert "quickstart.db" in quickstart
    assert "--db clinic.db" not in quickstart
    for phrase in ("conflict_pending", "former", "near-name", "supervisor", "pending applicant"):
        assert phrase in readme
