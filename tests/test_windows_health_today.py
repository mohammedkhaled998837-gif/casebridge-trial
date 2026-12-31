"""Windows common cause: no POSIX mode bits, no system tzdata.

A normal Windows file reports mode 0o666 (438) whatever its ACL
says, so health must not call a healthy clinic degraded for not
being 0o600 there (that is what made the README workday print
status=degraded on Windows). And the today page must render with
the device date / UTC when choices are not entered yet or the
chosen zone cannot be resolved, instead of crashing and losing
today's deadlines.
"""

import os
from datetime import date, datetime, timezone
from types import SimpleNamespace

from casebridge import observability, screen_today, settings
from casebridge.errors import ValidationError
from casebridge.screen_today import _today, _zone
from casebridge.store import private_file_mode_decision


def _pin_scenario_day(monkeypatch):
    """Pin the today page's day sources to 2026-01-07.

    The fallback must return the scenario day whatever day the
    suite runs, so the assertions name that day instead of
    comparing against the real calendar day.
    """

    class _ScenarioDate(date):
        @classmethod
        def today(cls):
            return date(2026, 1, 7)

    class _ScenarioDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            base = datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)
            return base.astimezone(tz) if tz is not None else base.replace(tzinfo=None)

    monkeypatch.setattr(screen_today, "date", _ScenarioDate)
    monkeypatch.setattr(screen_today, "datetime", _ScenarioDatetime)


def test_private_file_mode_decision_is_one_rule_for_both_platforms():
    # POSIX (Linux/macOS) keeps full strength: exactly 0o600.
    assert private_file_mode_decision(0o600, "posix")[0] is True
    ok, note = private_file_mode_decision(0o644, "posix")
    assert ok is False and "0o600" in note
    assert private_file_mode_decision(0o666, "posix")[0] is False
    # Windows: 0o666 is the normal writable report and access comes
    # from the user account; read-only 0o444 still fails.
    ok, note = private_file_mode_decision(0o666, "nt")
    assert ok is True and "user account" in note
    ok, note = private_file_mode_decision(0o444, "nt")
    assert ok is False and "user account" in note


def test_health_windows_mode_0666_is_not_degraded(clinic, monkeypatch):
    path = clinic["store"].path
    os.chmod(path, 0o666)  # noqa: S103 Windows-normal mode on purpose
    monkeypatch.setattr(observability.os, "name", "nt")
    try:
        result = observability.health(clinic["store"])
    finally:
        os.chmod(path, 0o600)
    assert result["database_mode"] == "0o666"
    assert "user account" in result["database_permissions"]
    assert result["problems"] == []
    assert result["status"] == "ok"


def test_today_and_zone_survive_unentered_choices(monkeypatch) -> None:
    _pin_scenario_day(monkeypatch)

    def no_choices() -> SimpleNamespace:
        # The real program raises a named CasebridgeError (here
        # ValidationError from load_user_choices) when choices are
        # not entered yet; an unexpected error must still surface.
        raise ValidationError("choices not entered yet")

    screen = SimpleNamespace(choices=no_choices)
    assert _zone(screen) is timezone.utc
    assert _today(screen) == date(2026, 1, 7)


def test_today_and_zone_survive_corrupt_choices_file(tmp_path, monkeypatch) -> None:
    _pin_scenario_day(monkeypatch)
    # A choices file that is corrupt JSON, or saved in a broken
    # encoding, is a named CasebridgeError from load_user_choices,
    # so the today page falls back instead of crashing.
    for raw in (b"{not json", b"\xff\xfe{\x00"):
        path = tmp_path / "choices.json"
        path.write_bytes(raw)
        screen = SimpleNamespace(choices=lambda p=path: settings.load_user_choices(p))
        assert _zone(screen) is timezone.utc
        assert _today(screen) == date(2026, 1, 7)


def test_today_and_zone_survive_unresolvable_zone(monkeypatch) -> None:
    _pin_scenario_day(monkeypatch)
    screen = SimpleNamespace(choices=lambda: SimpleNamespace(clinic_timezone="No/Such_Zone"))
    assert _zone(screen) is timezone.utc
    assert _today(screen) == date(2026, 1, 7)
