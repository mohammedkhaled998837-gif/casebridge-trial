"""Optional error tracking, gated by environment.

Nothing is sent anywhere unless ``CASEBRIDGE_SENTRY_DSN`` is set and
the optional ``sentry`` extra (sentry-sdk) is installed. Domain
refusals (``CasebridgeError``) are expected operational answers and
are never reported; only unexpected exceptions are captured, tagged
with the command name and error class. No client data, database
contents, or command arguments are attached: a clinic tool must not
turn its crash reporter into a side channel for who sought help.
"""

import os
from collections.abc import Mapping

from .entries import Record

ENV_DSN = "CASEBRIDGE_SENTRY_DSN"
ENV_ENVIRONMENT = "CASEBRIDGE_SENTRY_ENVIRONMENT"

_enabled = False


def init_error_tracking(env: Mapping[str, str] | None = None) -> bool:
    """Initialise Sentry when a DSN is configured; return whether active.

    Safe to call repeatedly and safe when sentry-sdk is absent: a
    missing optional dependency disables tracking instead of breaking
    the CLI. The DSN itself is never logged.
    """
    global _enabled
    environ = os.environ if env is None else env
    dsn = (environ.get(ENV_DSN) or "").strip()
    if not dsn:
        _enabled = False
        return False
    try:
        import sentry_sdk
    except ImportError:
        _enabled = False
        return False
    options: Record = {
        "dsn": dsn,
        "environment": (environ.get(ENV_ENVIRONMENT) or "production").strip() or "production",
        "send_default_pii": False,
        "traces_sample_rate": 0.0,
    }
    sentry_sdk.init(**options)
    _enabled = True
    return True


def error_tracking_enabled() -> bool:
    return _enabled


def capture_unexpected(exc: BaseException, *, command: str) -> bool:
    """Report an unexpected exception; no-op when tracking is off."""
    if not _enabled:
        return False
    try:
        import sentry_sdk
    except ImportError:  # pragma: no cover - init already proved importable
        return False
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("command", command)
        scope.set_tag("error_class", type(exc).__name__)
        sentry_sdk.capture_exception(exc)
    return True


def status() -> Record:
    """Non-sensitive posture for the health report (never the DSN)."""
    return {"error_tracking": "sentry" if _enabled else "disabled"}
