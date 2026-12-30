"""One clinic date everywhere, even when the device clock is UTC.

At 00:30 in Cairo (UTC+2 in January) the UTC device still says the
previous day. Intakes received "today" at the clinic must not be
refused as future, reports must age from the clinic day, and a
report period covering one clinic day must run from clinic midnight
to clinic midnight -- an appointment at 22:30 UTC is 00:30 the next
clinic day, not part of the UTC day it was written in.
"""

from datetime import date, datetime, timezone

import pytest

from casebridge import annual_pack, annual_report, intakes, reports, settings
from casebridge.errors import RuleError
from tests.conftest import ACTOR, make_matter, make_person

CAIRO = "Africa/Cairo"
# 2026-01-05T22:30Z is 2026-01-06 00:30 in Cairo; a UTC device
# still calls it 2026-01-05.
INSTANT = datetime(2026, 1, 5, 22, 30, tzinfo=timezone.utc)
DEVICE_DAY = date(2026, 1, 5)
CLINIC_DAY = date(2026, 1, 6)


class _DeviceDate(date):
    @classmethod
    def today(cls):
        return cls(DEVICE_DAY.year, DEVICE_DAY.month, DEVICE_DAY.day)


@pytest.fixture()
def clinic_clock(monkeypatch):
    """Device in UTC on Jan 5; clinic in Cairo already on Jan 6."""
    for module in (intakes, reports, annual_pack):
        monkeypatch.setattr(module, "date", _DeviceDate, raising=False)
    monkeypatch.setattr(
        settings, "clinic_now", lambda zone: INSTANT.astimezone(zone), raising=False
    )


def test_intake_received_on_clinic_today_is_not_future(clinic, clinic_clock):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Walked in after midnight clinic time",
        received_on=CLINIC_DAY.isoformat(),
        clinic_timezone=CAIRO,
    )
    assert intake["received_on"] == "2026-01-06"
    updated = intakes.update_intake(
        store,
        ACTOR,
        intake["id"],
        summary="Walked in after midnight clinic time",
        issue_area="housing",
        received_on=CLINIC_DAY.isoformat(),
        clinic_timezone=CAIRO,
    )
    assert updated["received_on"] == "2026-01-06"
    # The day after clinic today is still the future.
    with pytest.raises(RuleError, match="in the future"):
        intakes.add_intake(
            store,
            ACTOR,
            person_id=person["id"],
            issue_area="housing",
            summary="Tomorrow",
            received_on="2026-01-07",
            clinic_timezone=CAIRO,
        )


def test_reports_age_from_clinic_today(clinic, clinic_clock):
    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic)
    store.conn.execute(
        "INSERT INTO deadlines (matter_id, title, kind, due_on, status, created_at)"
        " VALUES (?, 'File answer', 'court', '2026-01-05', 'pending', '2026-01-02')",
        (matter["id"],),
    )
    store.conn.execute(
        "INSERT INTO referrals (matter_id, organisation, reason, status, sent_on,"
        " follow_up_on, created_at) VALUES (?, 'Shelter', 'Housing', 'sent',"
        " '2026-01-05', '2026-01-06', '2026-01-05')",
        (matter["id"],),
    )
    store.conn.commit()

    summary = reports.summary(store, clinic_timezone=CAIRO)
    assert summary["as_of"] == "2026-01-06"
    # Due Jan 5 is overdue on clinic Jan 6, not due today (device Jan 5).
    assert summary["deadlines_overdue"] == 1

    deadlines = reports.deadline_report(store, within_days=0, clinic_timezone=CAIRO)
    assert deadlines["as_of"] == "2026-01-06"
    assert [row["days_until_due"] for row in deadlines["overdue"]] == [-1]
    assert deadlines["upcoming"] == []

    aging = reports.referral_aging(store, clinic_timezone=CAIRO)
    assert aging[0]["days_open"] == 1
    assert aging[0]["follow_up_due"] is True


def test_annual_overview_uses_clinic_today(clinic, clinic_clock):
    store = clinic["store"]
    annual_report.create_report(
        store,
        ACTOR,
        year=2026,
        period_start="2026-01-06",
        period_end="2026-01-06",
        publication_target_on="2026-01-05",
    )
    overview = annual_pack.annual_overview(store, clinic_timezone=CAIRO)
    assert overview["as_of"] == "2026-01-06"
    assert overview["reports"][0]["publication_overdue"] is True


def _seed_boundary_instants(clinic):
    """Completed rows at clinic-midnight boundaries of Jan 6 Cairo.

    Cairo midnight starting Jan 6 is Jan 5 22:00Z; midnight ending it
    is Jan 6 22:00Z. One row sits exactly on each bound and one a
    minute before the start, so a clinic Jan 6 period counts exactly
    the first. Written with a +05:00 offset too, so slicing the text
    or the UTC date both give the wrong day.
    """
    store = clinic["store"]
    person, _intake, matter = make_matter(clinic)
    starts = (
        "2026-01-06T03:00:00+05:00",  # Jan 5 22:00Z = Jan 6 00:00 Cairo: in
        "2026-01-05T21:59:00+00:00",  # Jan 5 23:59 Cairo: out
        "2026-01-06T22:00:00+00:00",  # Jan 7 00:00 Cairo: out
    )
    for start in starts:
        store.conn.execute(
            "INSERT INTO appointments (matter_id, person_id, staff_id, starts_at,"
            " ends_at, mode, purpose, status, created_at) VALUES (?, ?, ?, ?, ?,"
            " 'office', 'Advice', 'completed', '2026-01-02')",
            (matter["id"], person["id"], clinic["attorney"]["id"], start, start),
        )
        store.conn.execute(
            "INSERT INTO clinic_sessions (title, starts_at, ends_at, capacity,"
            " status, created_at, updated_at) VALUES ('Clinic', ?, ?, 5,"
            " 'completed', '2026-01-02', '2026-01-02')",
            (start, start),
        )
    store.conn.execute(
        "INSERT INTO outreach_locations (name, normalized_name, created_at, updated_at)"
        " VALUES ('Hall', 'hall', '2026-01-02', '2026-01-02')"
    )
    location_id = store.conn.execute("SELECT id FROM outreach_locations").fetchone()[0]
    for start in starts:
        store.conn.execute(
            "INSERT INTO outreach_visits (location_id, title, starts_at, ends_at,"
            " status, created_at, updated_at) VALUES (?, 'Visit', ?, ?, 'completed',"
            " '2026-01-02', '2026-01-02')",
            (location_id, start, start),
        )
    store.conn.commit()


def test_funder_period_bounds_are_clinic_midnights(clinic, clinic_clock):
    _seed_boundary_instants(clinic)
    report = reports.funder_report(
        clinic["store"],
        since="2026-01-06",
        until="2026-01-06",
        small_cell_threshold=1,
        clinic_timezone=CAIRO,
    )
    assert report["appointments_by_status"] == {"completed": {"count": 1}}


def test_annual_figures_bounds_are_clinic_midnights(clinic, clinic_clock):
    _seed_boundary_instants(clinic)
    store = clinic["store"]
    report = annual_report.create_report(
        store, ACTOR, year=2026, period_start="2026-01-06", period_end="2026-01-06"
    )
    collected = annual_pack.collect_figures(store, ACTOR, report["id"], clinic_timezone=CAIRO)
    figures = {f["key"]: f["value"] for f in collected["collected"]}
    assert figures["sessions_completed"] == 1
    assert figures["outreach_visits_completed"] == 1
