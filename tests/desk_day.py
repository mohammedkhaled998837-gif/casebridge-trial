"""The one desk day every test runs on, whatever the calendar says.

Scenario tests write happened events up to 2027-05-21 and plans and
expiries from 2027-06-01 on, so the desk day sits between them:
every happened event has happened, and no plan or expiry has come
due yet. The clock starts at 09:00 on that day and keeps moving
with real elapsed time, so stamps taken during a test still order
the way they would at a real desk, while the day itself does not
move under the suite.

conftest installs the DeskDate/DeskDatetime classes below as the
datetime module's date/datetime before the program or any test
module is imported, so every ``date.today()`` and
``datetime.now()`` reached during a test -- in the tests and in
the program's own default days -- reads this clock instead of the
machine calendar. The autouse fixture in conftest also points the
program's one ``validation.today()`` at :func:`today` and restarts
the clock for each test. No program code changes: outside the
tests the real calendar still decides.
"""

import datetime as _datetime_module
import re
import sqlite3
import threading
import time
from datetime import date as _RealDate, datetime as _RealDatetime, timezone as _timezone

DESK_DAY = _RealDate(2027, 5, 21)
_DESK_START = _RealDatetime(2027, 5, 21, 9, 0, 0)

_lock = threading.Lock()
_started_at = time.monotonic()


def reset_clock() -> None:
    """Restart the desk clock at 09:00 on the desk day."""
    global _started_at
    with _lock:
        _started_at = time.monotonic()


def now(tz=None) -> _RealDatetime:
    """The desk clock: fixed day, moving time."""
    with _lock:
        elapsed = time.monotonic() - _started_at
    moment = _DESK_START + _datetime_module.timedelta(seconds=elapsed)
    if tz is not None:
        moment = moment.replace(tzinfo=_timezone.utc).astimezone(tz)
    return moment


def today() -> _RealDate:
    """The desk day the program's validation.today() starts from."""
    return DESK_DAY


class _LikeDate(type(_RealDate)):
    """Every real date counts as a desk date, a datetime included, as in the standard library."""

    def __instancecheck__(cls, instance):
        return isinstance(instance, _RealDate)


class _LikeDatetime(type(_RealDatetime)):
    """Every real datetime counts as a desk datetime."""

    def __instancecheck__(cls, instance):
        return isinstance(instance, _RealDatetime)


class DeskDate(_RealDate, metaclass=_LikeDate):
    """A date whose today() is the desk day."""

    @classmethod
    def today(cls):
        return cls(DESK_DAY.year, DESK_DAY.month, DESK_DAY.day)


class DeskDatetime(_RealDatetime, metaclass=_LikeDatetime):
    """A datetime whose now()/today()/utcnow() read the desk clock."""

    @classmethod
    def now(cls, tz=None):
        moment = now(tz)
        return cls(
            moment.year,
            moment.month,
            moment.day,
            moment.hour,
            moment.minute,
            moment.second,
            moment.microsecond,
            tzinfo=moment.tzinfo,
        )

    @classmethod
    def today(cls):
        return cls.now()

    @classmethod
    def utcnow(cls):
        return cls.now(_timezone.utc).replace(tzinfo=None)

    def date(self):
        return DeskDate(self.year, self.month, self.day)


def install() -> None:
    """Make later ``from datetime import date/datetime`` read the desk.

    Called by conftest before the program or any test module is
    imported, so import-time ``date.today()`` constants in tests
    also land on the desk day.
    """
    _datetime_module.date = DeskDate
    _datetime_module.datetime = DeskDatetime


_SQL_NOW = re.compile(r"\b(date|datetime|julianday)\('now'")


def desk_sql(sql: str) -> str:
    """Point SQLite's own 'now' at the desk clock, modifiers kept."""
    stamp = now().strftime("%Y-%m-%d %H:%M:%S")
    return _SQL_NOW.sub(rf"\1('{stamp}'", sql)


_connection_classes: dict = {}


def desk_connection_class(factory):
    """Subclass a sqlite3 connection factory so its SQL reads the desk.

    Health counts ask SQLite for date('now'); without this they
    would keep moving with the machine calendar while every other
    clock in the test stands on the desk day. The program's own
    guarded connection keeps its guards: this only rewrites the
    'now' literal before the guarded execute sees the statement.
    """
    if factory in _connection_classes:
        return _connection_classes[factory]
    base = factory or sqlite3.Connection

    class DeskConnection(base):  # type: ignore[valid-type,misc]
        def execute(self, sql, parameters=(), /):
            return super().execute(desk_sql(sql), parameters)

        def executemany(self, sql, seq_of_parameters, /):
            return super().executemany(desk_sql(sql), seq_of_parameters)

        def executescript(self, sql_script, /):
            return super().executescript(desk_sql(sql_script))

        def cursor(self, factory=None):
            # Keep the program's own guarded cursor, only teaching
            # its execute the desk day as well. No factory means
            # call with no argument: a plain sqlite3 connection
            # cannot take an explicit None factory, while the
            # guarded connection treats no argument as its own
            # guarded cursor.
            if factory is None:
                cursor = super().cursor()
            else:
                cursor = super().cursor(factory)
            try:
                cursor.__class__ = _desk_cursor_class(type(cursor))
            except TypeError:
                # A plain sqlite3.Cursor is an immutable type, so
                # it cannot be reclassed in place; ask the
                # connection for the desk subclass instead. The
                # guarded cursor is a Python subclass and takes
                # the in-place path above, keeping its guard.
                cursor = super().cursor(_desk_cursor_class(type(cursor)))
            return cursor

    _connection_classes[factory] = DeskConnection
    return DeskConnection


_cursor_classes: dict = {}


def _desk_cursor_class(base):
    if base not in _cursor_classes:

        class DeskCursor(base):  # type: ignore[valid-type,misc]
            def execute(self, sql, parameters=(), /):
                return super().execute(desk_sql(sql), parameters)

            def executemany(self, sql, seq_of_parameters, /):
                return super().executemany(desk_sql(sql), seq_of_parameters)

            def executescript(self, sql_script, /):
                return super().executescript(desk_sql(sql_script))

        _cursor_classes[base] = DeskCursor
    return _cursor_classes[base]
