"""Named errors only: an unexpected bug must not look like 'not set yet'."""

import pytest

from casebridge import cli, screen_today
from casebridge.errors import ValidationError


class _Screen:
    def __init__(self, exc):
        self._exc = exc

    def choices(self):
        raise self._exc


def test_today_choices_not_entered_falls_back():
    screen = _Screen(ValidationError("choices not entered"))
    assert screen_today._today(screen) is not None
    assert screen_today._zone(screen) is not None


def test_today_unexpected_error_is_not_swallowed():
    screen = _Screen(RuntimeError("bug"))
    with pytest.raises(RuntimeError):
        screen_today._today(screen)
    with pytest.raises(RuntimeError):
        screen_today._zone(screen)


def test_attention_unexpected_error_is_not_swallowed(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(screen_today.attention, "attention_report", boom)
    screen = _Screen(None)
    screen.choices = lambda: object()
    screen.store = object()
    with pytest.raises(RuntimeError):
        screen_today._attention_counts(screen, screen_today.date.today())


def test_saved_currency_unexpected_error_is_not_swallowed(monkeypatch, tmp_path):
    db = tmp_path / "x.db"
    db.write_bytes(b"not a database")

    def boom(path):
        raise RuntimeError("bug")

    monkeypatch.setattr(cli, "Store", boom)
    with pytest.raises(RuntimeError):
        cli._saved_clinic_currency(str(db))
    with pytest.raises(RuntimeError):
        cli._saved_grant_currency(str(db), "1")
