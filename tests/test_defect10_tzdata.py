"""Defect 10: Windows has no system IANA database for zoneinfo.

pyproject must pull in the tzdata package on Windows only, and the
today page's UTC fallback must not itself need the database:
ZoneInfo("UTC") raises ZoneInfoNotFoundError on a Windows install
without tzdata, while datetime.timezone.utc never does.
"""

import re
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from casebridge import screen_today, settings
from casebridge.errors import ValidationError
from casebridge.screen_today import _today, _zone
from casebridge.settings import clinic_day_bounds


def _dependencies() -> list[str]:
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10: read the one-line list
        match = re.search(r"^dependencies\s*=\s*\[(.*)\]\s*$", text, re.MULTILINE)
        assert match, "pyproject.toml has no dependencies list"
        return re.findall(r'"([^"]+)"', match.group(1))
    return tomllib.loads(text)["project"]["dependencies"]


def test_tzdata_declared_for_windows_only() -> None:
    tzdata = [dep for dep in _dependencies() if dep.lower().startswith("tzdata")]
    assert tzdata, "tzdata missing: ZoneInfo names fail on Windows"
    marker = tzdata[0].replace(" ", "").replace('"', "'").lower()
    assert ";sys_platform=='win32'" in marker, tzdata[0]


def test_zone_fallback_is_timezone_utc_not_zoneinfo(monkeypatch) -> None:
    # Pin the today page's day sources to the scenario day so the
    # fallback is judged on 2026-01-07 whatever day the suite runs.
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
    empty = SimpleNamespace(choices=lambda: SimpleNamespace(clinic_timezone=""))
    assert _zone(empty) is timezone.utc
    assert _today(empty) == date(2026, 1, 7)

    def no_choices() -> SimpleNamespace:
        # The real program raises a named CasebridgeError (here
        # ValidationError from load_user_choices) when choices are
        # not entered yet; an unexpected error must still surface.
        raise ValidationError("choices not entered yet")

    assert _zone(SimpleNamespace(choices=no_choices)) is timezone.utc


def test_zone_named_clinic_timezone_still_zoneinfo() -> None:
    cairo = SimpleNamespace(choices=lambda: SimpleNamespace(clinic_timezone="Africa/Cairo"))
    zone = _zone(cairo)
    assert isinstance(zone, ZoneInfo) and str(zone) == "Africa/Cairo"


def test_clinic_day_bounds_without_iana_database_uses_timezone_utc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No clinic zone chosen: bounds are UTC and must not need ZoneInfo.

    On Windows without the tzdata package every ZoneInfo lookup
    raises, including ZoneInfo("UTC"); the empty-zone fallback is
    datetime.timezone.utc, exactly like the today page's.
    """

    def no_iana(name: str) -> ZoneInfo:
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr(settings, "ZoneInfo", no_iana)
    start, end = clinic_day_bounds(date(2026, 1, 7), date(2026, 1, 7), "")
    assert start == datetime(2026, 1, 7, tzinfo=timezone.utc)
    assert end == datetime(2026, 1, 8, tzinfo=timezone.utc)
    assert start is not None and start.tzinfo is timezone.utc
    assert end is not None and end.tzinfo is timezone.utc


def test_uv_lock_matches_pyproject_tzdata_windows_dependency() -> None:
    """uv.lock must carry every runtime dependency pyproject declares.

    pyproject declares tzdata for win32; a lock regenerated without
    it installs a Windows clinic with no IANA database at all, so
    the lock's casebridge dependencies, its requires-dist metadata
    and its package list must all name tzdata with the win32 marker.
    """
    root = Path(__file__).resolve().parents[1]
    declared = {
        re.split(r"[<>=!~;\[ ]", dep, maxsplit=1)[0].strip().lower() for dep in _dependencies()
    }
    lock_text = (root / "uv.lock").read_text()
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10: read the lock as text
        package_names = set(re.findall(r'\[\[package\]\]\s*\nname = "([^"]+)"', lock_text))
        blocks = re.split(r"\[\[package\]\]\s*\n", lock_text)
        casebridge = next(b for b in blocks if b.startswith('name = "casebridge"'))
        locked = set(re.findall(r'\{ name = "([^"]+)"', casebridge))
        assert "tzdata" in casebridge and "win32" in casebridge, (
            "uv.lock casebridge entry does not name tzdata for win32; "
            "regenerate uv.lock with uv so it matches pyproject.toml"
        )
    else:
        lock = tomllib.loads(lock_text)
        package_names = {pkg["name"].lower() for pkg in lock["package"]}
        casebridge_pkg = next(p for p in lock["package"] if p["name"] == "casebridge")
        locked = {dep["name"].lower() for dep in casebridge_pkg.get("dependencies", [])}
        tzdata_deps = [
            dep for dep in casebridge_pkg.get("dependencies", []) if dep["name"].lower() == "tzdata"
        ]
        assert tzdata_deps and "win32" in str(tzdata_deps[0].get("marker", "")), (
            "uv.lock casebridge dependencies do not name tzdata for win32; "
            "regenerate uv.lock with uv so it matches pyproject.toml"
        )
        requires_dist = casebridge_pkg.get("metadata", {}).get("requires-dist", [])
        assert any(
            entry["name"].lower() == "tzdata" and "win32" in str(entry.get("marker", ""))
            for entry in requires_dist
        ), "uv.lock requires-dist metadata does not name tzdata for win32"
    assert declared <= locked, (
        f"uv.lock casebridge dependencies {sorted(locked)} miss pyproject "
        f"dependencies {sorted(declared - locked)}"
    )
    assert declared <= package_names, (
        f"uv.lock has no package entry for {sorted(declared - package_names)}"
    )


def test_requirements_dev_carries_tzdata_for_windows_only() -> None:
    """The documented install must actually deliver tzdata on Windows.

    README/CONTRIBUTING/CI install requirements-dev.txt and then the
    project with ``--no-deps``, so pyproject's win32 tzdata line is
    never installed by that path. The locked requirements file must
    carry tzdata itself, pinned to the uv.lock version and gated to
    win32 only, or a Windows clinic still has no IANA database.
    """
    root = Path(__file__).resolve().parents[1]
    lines = [
        line.strip()
        for line in (root / "requirements-dev.txt").read_text().splitlines()
        if line.strip().lower().startswith("tzdata")
    ]
    assert lines, (
        "requirements-dev.txt has no tzdata line; the documented "
        "--no-deps install leaves Windows without an IANA database"
    )
    marker = lines[0].replace(" ", "").replace('"', "'").lower()
    assert ";sys_platform=='win32'" in marker, lines[0]
    lock_text = (root / "uv.lock").read_text()
    locked = re.search(r'\[\[package\]\]\s*\nname = "tzdata"\s*\nversion = "([^"]+)"', lock_text)
    assert locked, "uv.lock has no tzdata package version"
    assert f"tzdata=={locked.group(1)}" in marker, (
        f"requirements-dev.txt tzdata pin {lines[0]!r} does not match "
        f"uv.lock tzdata {locked.group(1)}"
    )
