"""Overlap checks must compare instants, not ISO text.

A booking entered with a different UTC offset than the existing one
(a remote interpreter, the DST fall-back day) is the same instant
written another way. Text comparison of '10:00+02:00' against
'09:30+00:00' misses a real overlap and double-books; the reverse
pair invents a clash that is not there.
"""

import pytest

from casebridge import governance, vehicle_pool
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def _vehicle(clinic):
    return vehicle_pool.add_vehicle(
        clinic["store"],
        ACTOR,
        code="VAN-26",
        registration="PLATE-26",
        odometer_km=1000,
        inspection_due_on="2027-06-01",
        insurance_due_on="2027-06-01",
    )


def _book(clinic, vehicle_id, starts, ends):
    return vehicle_pool.book_vehicle(
        clinic["store"],
        ACTOR,
        vehicle_id=vehicle_id,
        driver_staff_id=clinic["attorney"]["id"],
        starts_at=starts,
        ends_at=ends,
    )


def test_vehicle_overlap_across_offsets(clinic):
    vehicle = _vehicle(clinic)
    # 10:00-11:00+02:00 is 08:00-09:00 UTC.
    _book(clinic, vehicle["id"], "2026-12-05T10:00:00+02:00", "2026-12-05T11:00:00+02:00")
    # 08:30-09:30 UTC overlaps 08:30-09:00 UTC: must be refused.
    with pytest.raises(RuleError):
        _book(clinic, vehicle["id"], "2026-12-05T08:30:00+00:00", "2026-12-05T09:30:00+00:00")
    # 09:00-10:00 UTC starts exactly when the first ends: must be accepted.
    _book(clinic, vehicle["id"], "2026-12-05T09:00:00+00:00", "2026-12-05T10:00:00+00:00")


def test_vehicle_no_false_clash_across_offsets(clinic):
    vehicle = _vehicle(clinic)
    # 09:00-10:00+02:00 is 07:00-08:00 UTC.
    _book(clinic, vehicle["id"], "2026-12-05T09:00:00+02:00", "2026-12-05T10:00:00+02:00")
    # 08:30-09:30 UTC is after it ends: must be accepted.
    _book(clinic, vehicle["id"], "2026-12-05T08:30:00+00:00", "2026-12-05T09:30:00+00:00")


def test_meeting_overlap_across_offsets(clinic):
    store = clinic["store"]
    governance.add_board_member(
        store, ACTOR, full_name="Mona Adel", appointed_on="2026-01-01", role="chair"
    )
    # 10:00-11:00+02:00 is 08:00-09:00 UTC.
    governance.schedule_meeting(
        store,
        ACTOR,
        title="Board",
        starts_at="2026-12-05T10:00:00+02:00",
        ends_at="2026-12-05T11:00:00+02:00",
    )
    with pytest.raises(RuleError):
        governance.schedule_meeting(
            store,
            ACTOR,
            title="Board again",
            starts_at="2026-12-05T08:30:00+00:00",
            ends_at="2026-12-05T09:30:00+00:00",
        )
