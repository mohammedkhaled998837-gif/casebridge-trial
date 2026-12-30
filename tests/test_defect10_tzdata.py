"""Defect 10: Windows has no system IANA database for zoneinfo.

pyproject must pull in the tzdata package on Windows only, and the
today page's UTC fallback must not itself need the database:
ZoneInfo("UTC") raises ZoneInfoNotFoundError on a Windows install
without tzdata, while datetime.timezone.utc never does.
"""

import re
from datetime import timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from casebridge.screen_today import _zone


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


def test_zone_fallback_is_timezone_utc_not_zoneinfo() -> None:
    empty = SimpleNamespace(choices=lambda: SimpleNamespace(clinic_timezone=""))
    assert _zone(empty) is timezone.utc

    def no_choices() -> SimpleNamespace:
        raise RuntimeError("choices not entered yet")

    assert _zone(SimpleNamespace(choices=no_choices)) is timezone.utc


def test_zone_named_clinic_timezone_still_zoneinfo() -> None:
    cairo = SimpleNamespace(choices=lambda: SimpleNamespace(clinic_timezone="Africa/Cairo"))
    zone = _zone(cairo)
    assert isinstance(zone, ZoneInfo) and str(zone) == "Africa/Cairo"
