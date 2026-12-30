"""Look-alike ISO dates must be refused, not moved to another day.

Hand check: the ISO week date 2026-W01-1 is Monday 2025-12-29, not a
day in January 2026, and the basic form 20260105 is not the documented
YYYY-MM-DD shape. A deadline or appointment typed either way was
silently stored on a different day than the one written.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from casebridge.errors import ValidationError
from casebridge.import_files import parse_day_cell
from casebridge.validation import parse_date, parse_datetime


def test_parse_date_refuses_look_alike_shapes_by_name() -> None:
    for bad in ("2026-W01-1", "20260105", "2026-1-5"):
        with pytest.raises(ValidationError, match="deadline must be an ISO date"):
            parse_date(bad, "deadline")
    assert parse_date("2026-01-05", "deadline") == date(2026, 1, 5)
    assert parse_date(" 2028-02-29 ", "deadline") == date(2028, 2, 29)


def test_parse_datetime_refuses_look_alike_shapes_by_name() -> None:
    for bad in ("2026-W01-1T10:00+02:00", "20260105T1000+02:00", "2026-01-05 10:00+02:00"):
        with pytest.raises(ValidationError, match="starts_at must be an ISO datetime"):
            parse_datetime(bad, "starts_at")
    expected = datetime(2026, 1, 5, 10, 0, tzinfo=timezone(timedelta(hours=2)))
    assert parse_datetime("2026-01-05T10:00+02:00", "starts_at") == expected
    assert parse_datetime("2026-01-05T08:00:00Z", "starts_at") == expected


def test_import_day_cell_refuses_look_alike_shapes_by_line() -> None:
    for bad in ("2026-W01-1", "20260105"):
        with pytest.raises(ValidationError, match="line 4: 'received_on'"):
            parse_day_cell(bad, "received_on", 4)
    assert parse_day_cell("2026-01-05", "received_on", 4) == date(2026, 1, 5)
