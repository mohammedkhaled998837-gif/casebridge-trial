"""rooms appraisals edges: attention, CSV privacy, health counts, guards."""

import csv
import io

import pytest
from conftest import CHOICES

from casebridge import (
    appraisals,
    attention,
    csv_import,
    intakes,
    observability,
    premises,
    rooms,
    site_keys,
    travel,
)
from casebridge.errors import RuleError
from tests.conftest import ACTOR


def _pin_health_day(monkeypatch, day):
    """Pin health's SQL today (SQLite date('now')) to the scenario day."""
    from casebridge import observability

    real_declared = observability.declared_counts
    real_equipment = observability.equipment_counts

    def declared(conn, specs):
        return real_declared(
            conn,
            tuple(
                spec.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
                for spec in specs
            ),
        )

    class _Conn:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *args):
            sql = (
                sql.replace("date('now'", f"date('{day}'")
                .replace("datetime('now'", f"datetime('{day}'")
                .replace("julianday('now'", f"julianday('{day}'")
            )
            return self._conn.execute(sql, *args)

    monkeypatch.setattr(observability, "declared_counts", declared)
    monkeypatch.setattr(
        observability, "equipment_counts", lambda specs, conn: real_equipment(specs, _Conn(conn))
    )


def _seed(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Main office")
    open_room = rooms.add_room(
        store,
        ACTOR,
        premises_id=site["id"],
        code="R9",
        name="Open plan corner",
        capacity=4,
        confidential=False,
    )
    rooms.book_room(
        store,
        ACTOR,
        room_id=open_room["id"],
        title="Sam Lee housing meeting",
        starts_at="2027-01-10T10:00:00+00:00",
        ends_at="2027-01-10T11:00:00+00:00",
        booked_by_staff_id=clinic["attorney"]["id"],
        min_booking_minutes=15,
        max_booking_minutes=720,
    )
    cycle = appraisals.add_cycle(
        store,
        ACTOR,
        code="FY26",
        title="FY26",
        period_start="2025-04-01",
        period_end="2026-03-31",
        due_on="2026-04-30",
    )
    appraisals.transition_cycle(store, ACTOR, cycle["id"], to_status="open")
    appraisals.schedule_appraisal(
        store,
        ACTOR,
        cycle_id=cycle["id"],
        staff_id=clinic["attorney"]["id"],
        reviewer_staff_id=clinic["supervisor"]["id"],
    )
    claim = travel.add_claim(
        store,
        ACTOR,
        reference="TRV-1",
        staff_id=clinic["attorney"]["id"],
        purpose="Visit Sam Lee at home",
        destination="Sam Lee address",
        travelled_on="2026-11-02",
        distance_km=10,
        rate_cents_per_km=45,
    )
    travel.submit_claim(store, ACTOR, claim["id"], on="2026-11-03")
    key = site_keys.add_key(store, ACTOR, code="K9", label="Records cabinet")
    site_keys.issue_key(
        store,
        ACTOR,
        key_id=key["id"],
        staff_id=clinic["attorney"]["id"],
        issued_on="2026-11-01",
        due_back_on="2026-11-15",
    )
    return site


def test_attention_surfaces_rooms_appraisals_items(clinic):
    _seed(clinic)
    report = attention.attention_report(clinic["store"], as_of="2026-12-25", choices=CHOICES)
    areas = {(i["area"], i["severity"]) for i in report["items"]}
    assert ("rooms", "high") in areas
    assert ("appraisals", "high") in areas
    assert ("travel", "medium") in areas
    assert ("keys", "medium") in areas
    messages = " ".join(i["message"] for i in report["items"])
    assert "Sam Lee" not in messages


def test_csv_exports_never_carry_private_fields(clinic, tmp_path):
    _seed(clinic)
    store = clinic["store"]
    expectations = {
        "room_bookings": "Sam Lee",
        "appraisals": "overall_rating",
        "travel_claims": "Sam Lee",
        "site_keys": "Records cabinet",
    }
    for entity, forbidden in expectations.items():
        path = tmp_path / f"{entity}.csv"
        csv_import.write_csv_export(store, entity, str(path))
        text = path.read_text(encoding="utf-8")
        assert forbidden not in text, entity
        rows = list(csv.reader(io.StringIO(text)))
        assert len(rows) == 2, entity  # header + one record


def test_health_counts_and_metrics(clinic, monkeypatch):
    _pin_health_day(monkeypatch, "2026-12-25")
    _seed(clinic)
    health = observability.health(clinic["store"])
    assert health["schema_version"] == 51
    assert health["active_rooms"] == 1
    assert health["non_confidential_client_meetings"] == 1
    assert health["open_appraisal_cycles"] == 1
    assert health["unfinished_appraisals"] == 1
    assert health["travel_claims_awaiting_decision"] == 1
    assert health["issued_site_keys"] == 1
    assert health["overdue_key_returns"] == 1
    metrics = observability.metrics_text(clinic["store"])
    assert "casebridge_lost_site_keys 0" in metrics
    assert "casebridge_travel_claims_awaiting_decision 1" in metrics


def test_inactive_staff_guards(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Annex")
    room = rooms.add_room(store, ACTOR, premises_id=site["id"], code="A1", name="Annex 1")
    leaver = intakes.add_staff(
        store, ACTOR, name="Lou Leaver", role="paralegal", languages="en", capacity=20
    )
    intakes.deactivate_staff(store, ACTOR, leaver["id"])
    with pytest.raises(RuleError, match="inactive"):
        rooms.book_room(
            store,
            ACTOR,
            room_id=room["id"],
            title="Meeting",
            starts_at="2027-01-10T10:00:00+00:00",
            ends_at="2027-01-10T11:00:00+00:00",
            booked_by_staff_id=leaver["id"],
            min_booking_minutes=15,
            max_booking_minutes=720,
        )
    with pytest.raises(RuleError, match="inactive"):
        travel.add_claim(
            store,
            ACTOR,
            reference="TRV-X",
            staff_id=leaver["id"],
            purpose="Trip",
            travelled_on="2026-12-01",
            distance_km=5,
            rate_cents_per_km=45,
        )
    key = site_keys.add_key(store, ACTOR, code="KX", label="Annex door")
    with pytest.raises(RuleError, match="inactive"):
        site_keys.issue_key(store, ACTOR, key_id=key["id"], staff_id=leaver["id"])


def test_audit_details_never_carry_private_text(clinic):
    _seed(clinic)
    rows = (
        clinic["store"]
        .conn.execute(
            "SELECT action, detail FROM audit_log WHERE action LIKE 'rooms.%'"
            " OR action LIKE 'travel.%' OR action LIKE 'appraisals.%'"
        )
        .fetchall()
    )
    assert rows
    for row in rows:
        assert "Sam Lee" not in row["detail"]
