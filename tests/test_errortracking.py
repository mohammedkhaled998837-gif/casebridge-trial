import sys
import types

from casebridge import errortracking
from casebridge.cli import main


class FakeScope:
    def __init__(self):
        self.tags = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set_tag(self, key, value):
        self.tags[key] = value


def install_fake_sentry(monkeypatch):
    fake = types.ModuleType("sentry_sdk")
    calls = {"init": [], "captured": []}
    fake.init = lambda **kw: calls["init"].append(kw)
    fake.new_scope = lambda: FakeScope()
    fake.capture_exception = lambda exc: calls["captured"].append(exc)
    monkeypatch.setitem(sys.modules, "sentry_sdk", fake)
    return calls


def test_disabled_without_dsn(monkeypatch):
    calls = install_fake_sentry(monkeypatch)
    assert errortracking.init_error_tracking({}) is False
    assert errortracking.error_tracking_enabled() is False
    assert errortracking.capture_unexpected(RuntimeError("x"), command="health") is False
    assert calls == {"init": [], "captured": []}
    assert errortracking.status() == {"error_tracking": "disabled"}


def test_enabled_with_dsn_and_captures(monkeypatch):
    calls = install_fake_sentry(monkeypatch)
    env = {"CASEBRIDGE_SENTRY_DSN": "https://example.invalid/1"}
    assert errortracking.init_error_tracking(env) is True
    assert calls["init"][0]["send_default_pii"] is False
    assert calls["init"][0]["traces_sample_rate"] == 0.0
    boom = RuntimeError("boom")
    assert errortracking.capture_unexpected(boom, command="health") is True
    assert calls["captured"] == [boom]
    assert errortracking.status() == {"error_tracking": "sentry"}
    errortracking.init_error_tracking({})  # reset for other tests


def test_cli_unexpected_error_is_internal_and_reported(monkeypatch, tmp_path, capsys):
    calls = install_fake_sentry(monkeypatch)
    monkeypatch.setenv("CASEBRIDGE_SENTRY_DSN", "https://example.invalid/1")

    def explode(store, args):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("casebridge.cli.dispatch", explode)
    code = main(["--db", str(tmp_path / "c.db"), "--json", "health"])
    assert code == 2
    err = capsys.readouterr().err
    assert "internal_error" in err
    assert "secret detail" not in err
    assert len(calls["captured"]) == 1
    errortracking.init_error_tracking({})


def test_cli_domain_error_not_reported(monkeypatch, tmp_path, capsys):
    calls = install_fake_sentry(monkeypatch)
    monkeypatch.setenv("CASEBRIDGE_SENTRY_DSN", "https://example.invalid/1")
    code = main(["--db", str(tmp_path / "c.db"), "--json", "intake-show", "99"])
    assert code == 1
    assert calls["captured"] == []
    errortracking.init_error_tracking({})
