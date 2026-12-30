import pytest

from casebridge import outreach
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def make_location(store, name="Riverside Hall", **kw):
    return outreach.add_location(store, ACTOR, name=name, area="North", capacity=30, **kw)


def test_location_duplicate_and_deactivate_blocked_by_open_visit(clinic):
    store = clinic["store"]
    loc = make_location(store)
    with pytest.raises(RuleError):
        make_location(store, name="riverside  hall")
    outreach.schedule_visit(
        store,
        ACTOR,
        location_id=loc["id"],
        title="Mobile clinic",
        starts_at="2026-02-01T09:00:00+00:00",
        ends_at="2026-02-01T12:00:00+00:00",
        max_visit_hours=12,
        lead_staff_id=clinic["attorney"]["id"],
        vehicle="Van 1",
        expected_attendance=20,
    )
    with pytest.raises(RuleError):
        outreach.deactivate_location(store, ACTOR, loc["id"])


def test_visit_conflicts_vehicle_location_staff_and_capacity(clinic):
    store = clinic["store"]
    loc = make_location(store)
    other = make_location(store, name="Library")
    outreach.schedule_visit(
        store,
        ACTOR,
        location_id=loc["id"],
        title="A",
        starts_at="2026-02-01T09:00:00+00:00",
        ends_at="2026-02-01T12:00:00+00:00",
        max_visit_hours=12,
        lead_staff_id=clinic["attorney"]["id"],
        vehicle="Van 1",
    )
    with pytest.raises(RuleError):  # vehicle
        outreach.schedule_visit(
            store,
            ACTOR,
            location_id=other["id"],
            title="B",
            starts_at="2026-02-01T10:00:00+00:00",
            ends_at="2026-02-01T11:00:00+00:00",
            max_visit_hours=12,
            vehicle="van 1",
        )
    with pytest.raises(RuleError):  # staff
        outreach.schedule_visit(
            store,
            ACTOR,
            location_id=other["id"],
            title="C",
            starts_at="2026-02-01T10:00:00+00:00",
            ends_at="2026-02-01T11:00:00+00:00",
            max_visit_hours=12,
            driver_staff_id=clinic["attorney"]["id"],
        )
    with pytest.raises(RuleError):  # capacity
        outreach.schedule_visit(
            store,
            ACTOR,
            location_id=loc["id"],
            title="D",
            starts_at="2026-02-02T09:00:00+00:00",
            ends_at="2026-02-02T10:00:00+00:00",
            max_visit_hours=12,
            expected_attendance=31,
        )
    with pytest.raises(ValidationError):
        outreach.schedule_visit(
            store,
            ACTOR,
            location_id=loc["id"],
            title="E",
            starts_at="2026-02-02T10:00:00+00:00",
            ends_at="2026-02-02T09:00:00+00:00",
            max_visit_hours=12,
        )


def test_visit_lifecycle_and_report(clinic):
    store = clinic["store"]
    loc = make_location(store)
    visit = outreach.schedule_visit(
        store,
        ACTOR,
        location_id=loc["id"],
        title="Mobile clinic",
        starts_at="2026-01-10T09:00:00+00:00",
        ends_at="2026-01-10T12:00:00+00:00",
        max_visit_hours=12,
        expected_attendance=10,
    )
    with pytest.raises(StateError):
        outreach.transition_visit(
            store, ACTOR, visit["id"], to_status="completed", actual_attendance=5
        )
    outreach.transition_visit(store, ACTOR, visit["id"], to_status="confirmed")
    done = outreach.transition_visit(
        store, ACTOR, visit["id"], to_status="completed", actual_attendance=14, mileage_km=22
    )
    assert done["actual_attendance"] == 14
    report = outreach.outreach_report(store, as_of="2026-01-20")
    assert report["visits_by_status"]["completed"] == 1
    assert report["by_area"][0]["attendance"] == 14
    assert report["not_visited_90d"] == []
    detail = outreach.get_location(store, loc["id"])
    assert detail["stats"]["mileage_km"] == 22
    outreach.deactivate_location(store, ACTOR, loc["id"])
    assert outreach.list_locations(store) == []


def test_visit_series_weekly_rota(clinic):
    store = clinic["store"]
    loc = make_location(store)
    result = outreach.schedule_visit_series(
        store,
        ACTOR,
        location_id=loc["id"],
        title="Weekly clinic",
        first_starts_at="2026-02-02T09:00:00+00:00",
        duration_minutes=180,
        occurrences=4,
        max_visit_hours=12,
        interval_days=7,
        vehicle="Van 1",
    )
    assert result["created"] == 4
    again = outreach.schedule_visit_series(
        store,
        ACTOR,
        location_id=loc["id"],
        title="Weekly clinic",
        first_starts_at="2026-02-02T09:00:00+00:00",
        duration_minutes=180,
        occurrences=4,
        max_visit_hours=12,
        interval_days=7,
        vehicle="Van 1",
    )
    assert again["created"] == 0 and len(again["skipped"]) == 4


def test_update_location(clinic):
    store = clinic["store"]
    loc = make_location(store)
    updated = outreach.update_location(
        store, ACTOR, loc["id"], capacity=45, step_free=True, contact_name="Jo"
    )
    assert updated["capacity"] == 45 and updated["step_free"] == 1


def test_visit_max_hours_is_clinic_choice_not_invented(clinic):
    store = clinic["store"]
    loc = make_location(store)
    ten_hours = {
        "location_id": loc["id"],
        "title": "Long clinic",
        "starts_at": "2026-03-01T08:00:00+00:00",
        "ends_at": "2026-03-01T18:00:00+00:00",
    }
    with pytest.raises((TypeError, ValidationError), match="max_visit_hours"):
        outreach.schedule_visit(store, ACTOR, **ten_hours)
    with pytest.raises(ValidationError, match="max_visit_hours|8 hours"):
        outreach.schedule_visit(store, ACTOR, max_visit_hours=8, **ten_hours)
    visit = outreach.schedule_visit(store, ACTOR, max_visit_hours=10, **ten_hours)
    assert visit["title"] == "Long clinic"
    for bad in (0, -1, True, "10"):
        with pytest.raises(ValidationError, match="max_visit_hours"):
            outreach.schedule_visit(
                store,
                ACTOR,
                location_id=loc["id"],
                title="Bad limit",
                starts_at="2026-03-02T09:00:00+00:00",
                ends_at="2026-03-02T10:00:00+00:00",
                max_visit_hours=bad,
            )
