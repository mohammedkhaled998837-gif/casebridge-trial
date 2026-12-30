"""Shared iso_or_none/days_since/row_name replacing hand-written
derived-date and name-enrichment expressions in service modules."""

from datetime import date

import pytest

from casebridge.entries import (
    days_since,
    iso_or_none,
    percent,
    report_dict,
    row_bool,
    row_int,
    row_text,
)
from casebridge.errors import NotFoundError, ValidationError
from casebridge.helpers import insert_created, row_name
from casebridge.validation import (
    as_of_day,
    optional_date,
    optional_iso,
    parse_date,
    require_present,
)


def test_iso_or_none_matches_hand_written_conditional() -> None:
    due = date(2026, 12, 28)
    assert iso_or_none(due) == (due.isoformat() if due else None)
    assert iso_or_none(None) is None


def test_days_since_matches_hand_written_difference() -> None:
    entry = {"received_on": "2026-12-20"}
    day = date(2026, 12, 28)
    assert days_since(entry, "received_on", day) == 8
    assert days_since(entry, "received_on", date(2026, 12, 20)) == 0
    assert days_since(entry, "received_on", date(2026, 12, 19)) == -1
    with pytest.raises(KeyError):
        days_since(entry, "missing_on", day)


def test_row_name_reads_name_and_keeps_get_row_errors(store) -> None:
    with store.write() as conn:
        staff_id = insert_created(
            conn, "staff", name="Amina", role="caseworker", languages="ar", capacity=1
        )
        assert row_name(conn, "staff", staff_id) == "Amina"
        assert row_name(conn, "staff", str(staff_id)) == "Amina"
        with pytest.raises(NotFoundError):
            row_name(conn, "staff", staff_id + 100)
        with pytest.raises(ValidationError):
            row_name(conn, "unknown_table", staff_id)


def test_latest_fields_copies_declared_kinds_and_none_without_latest() -> None:
    from casebridge.entries import latest_fields

    item: dict[str, object] = {"status": "in_use"}
    latest = {"outcome": "pass", "started_ok": 1, "fuel_pct": "80", "temp_c_x10": 215}
    latest_fields(
        item, latest, "outcome bool:started_ok int:fuel_pct tenth:temp_c_x10=latest_temp_c"
    )
    assert item == {
        "status": "in_use",
        "latest_outcome": "pass",
        "latest_started_ok": True,
        "latest_fuel_pct": 80,
        "latest_temp_c": 21.5,
    }
    latest_fields(item, None, "outcome bool:started_ok")
    assert item["latest_outcome"] is None
    assert item["latest_started_ok"] is None
    for spec in ("", "bogus:outcome", "outcome outcome", "outcome=bad-name", "9outcome"):
        with pytest.raises(ValidationError):
            latest_fields({}, latest, spec)


def test_latest_flags_derives_only_for_active_latest() -> None:
    from casebridge.entries import latest_flags

    item: dict[str, object] = {"status": "in_use", "sensor_count": 4}
    latest = {"zero_drift_pct": -7, "sensors_tested": 3, "alarm_ok": 0, "leak": 1}
    spec = (
        "drift_high:abs:zero_drift_pct>$ sensors_untested:sensors_tested<sensor_count "
        "alarm_faulty:!alarm_ok leak_detected:leak"
    )
    latest_flags(item, latest, True, spec, 5)
    assert item["drift_high"] is True
    assert item["sensors_untested"] is True
    assert item["alarm_faulty"] is True
    assert item["leak_detected"] is True
    # Inactive or missing latest: every flag false, comparison unevaluated
    # (the item field it would compare against is absent here).
    bare: dict[str, object] = {}
    latest_flags(bare, latest, False, spec, 5)
    assert bare == {
        "drift_high": False,
        "sensors_untested": False,
        "alarm_faulty": False,
        "leak_detected": False,
    }
    latest_flags(bare, None, True, spec, 5)
    assert not any(bare.values())
    for bad_spec, limits in (
        ("", ()),
        ("x:!y<z", ()),
        ("x:y<$", ()),
        ("x:y", (1,)),
        ("x:y x:z", ()),
    ):
        with pytest.raises(ValidationError):
            latest_flags({}, latest, True, bad_spec, *limits)


def test_optional_date_matches_hand_written_conditional() -> None:
    assert optional_date(None, "due_on") is None
    assert optional_date("2026-12-28", "due_on") == date(2026, 12, 28)
    assert optional_date(date(2026, 12, 28), "due_on") == date(2026, 12, 28)
    for bad in ("28/12/2026", 20261228, ""):
        with pytest.raises(ValidationError) as caught:
            optional_date(bad, "due_on")
        with pytest.raises(ValidationError) as expected:
            parse_date(bad, "due_on")
        assert str(caught.value) == str(expected.value)


def test_optional_iso_matches_hand_written_conditional() -> None:
    assert optional_iso(None, "due_on") is None
    assert optional_iso("2026-12-28", "due_on") == "2026-12-28"
    assert optional_iso(date(2026, 12, 28), "due_on") == date(2026, 12, 28).isoformat()
    for bad in ("28/12/2026", 20261228, ""):
        with pytest.raises(ValidationError) as caught:
            optional_iso(bad, "due_on")
        with pytest.raises(ValidationError) as expected:
            parse_date(bad, "due_on")
        assert str(caught.value) == str(expected.value)


def test_percent_matches_hand_written_conditional_rounding() -> None:
    assert percent(1, 4, digits=1) == round(100 * 1 / 4, 1)
    assert percent(1, 3, digits=1) == round(100 * 1 / 3, 1)
    assert percent(1, 3) == round(100 * 1 / 3)
    assert isinstance(percent(1, 3), int)
    assert percent(5, 0, digits=1) is None
    assert percent(5, 0, digits=1, empty=0.0) == 0.0
    assert percent(5, 0, digits=1, empty=100.0) == 100.0
    assert percent(0, 7, digits=1) == 0.0


def test_as_of_day_matches_hand_written_conditional() -> None:
    assert as_of_day("2026-12-28") == date(2026, 12, 28)
    assert as_of_day(date(2026, 12, 28), "on") == date(2026, 12, 28)
    assert as_of_day(None) == date.today()
    assert as_of_day(None, "on") == date.today()
    for bad in ("28/12/2026", 20261228, ""):
        with pytest.raises(ValidationError) as caught:
            as_of_day(bad, "on")
        with pytest.raises(ValidationError) as expected:
            parse_date(bad, "on")
        assert str(caught.value) == str(expected.value)


def test_row_field_helpers_match_hand_written_casts() -> None:
    entry = {"capacity": "12", "name": 7, "active": 1, "closed": 0}
    assert row_int(entry, "capacity") == int(entry["capacity"])
    assert row_text(entry, "name") == str(entry["name"])
    assert row_bool(entry, "active") is True
    assert row_bool(entry, "closed") is False
    with pytest.raises(KeyError):
        row_int(entry, "missing")


def test_report_dict_keeps_as_of_first_and_section_order() -> None:
    day = date(2026, 12, 28)
    body = report_dict(day, totals={"open": 2}, overdue=[], note="x")
    assert list(body) == ["as_of", "totals", "overdue", "note"]
    assert body == {"as_of": "2026-12-28", "totals": {"open": 2}, "overdue": [], "note": "x"}


def test_require_present_refuses_empty_with_declared_message() -> None:
    require_present("note", "note is required")
    require_present(1, "flag is required")
    for empty in ("", None, 0, False, []):
        with pytest.raises(ValidationError, match="note is required"):
            require_present(empty, "note is required")
