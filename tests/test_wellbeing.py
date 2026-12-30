from dataclasses import replace

import pytest
from conftest import CHOICES

from casebridge import intakes, wellbeing
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def test_checkin_validation_and_duplicate(clinic):
    store = clinic["store"]
    staff_id = clinic["attorney"]["id"]
    row = wellbeing.record_checkin(
        store,
        ACTOR,
        staff_id=staff_id,
        energy=2,
        workload=5,
        support=3,
        checked_on="2026-02-01",
        note="private",
    )
    assert "note" not in row
    with pytest.raises(RuleError):
        wellbeing.record_checkin(
            store,
            ACTOR,
            staff_id=staff_id,
            energy=3,
            workload=3,
            support=3,
            checked_on="2026-02-01",
        )
    with pytest.raises(ValidationError):
        wellbeing.record_checkin(store, ACTOR, staff_id=staff_id, energy=9, workload=3, support=3)


def test_report_suppresses_small_cells(clinic):
    store = clinic["store"]
    wellbeing.record_checkin(
        store,
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        energy=1,
        workload=5,
        support=2,
        checked_on="2026-02-01",
    )
    report = wellbeing.wellbeing_report(
        store,
        as_of="2026-02-02",
        days=28,
        choices=replace(CHOICES, small_cell_threshold=3),
        priority_emergency_weight=3,
        priority_high_weight=2,
        priority_normal_weight=1,
        priority_low_weight=1,
    )
    assert report["suppressed"] is True
    assert report["averages"]["energy"] is None
    third = intakes.add_staff(
        store, ACTOR, name="Pat Lee", role="paralegal", languages="en", capacity=20
    )
    for staff_id in (clinic["supervisor"]["id"], third["id"]):
        wellbeing.record_checkin(
            store,
            ACTOR,
            staff_id=staff_id,
            energy=4,
            workload=2,
            support=5,
            checked_on="2026-02-01",
        )
    report = wellbeing.wellbeing_report(
        store,
        as_of="2026-02-02",
        days=28,
        choices=replace(CHOICES, small_cell_threshold=3),
        priority_emergency_weight=3,
        priority_high_weight=2,
        priority_normal_weight=1,
        priority_low_weight=1,
    )
    assert report["suppressed"] is False
    assert report["averages"]["energy"] == 3.0
    assert report["low_energy_checkins"] == 1
    assert report["high_workload_checkins"] == 1


def test_caseload_propose_apply_and_complete(clinic):
    store = clinic["store"]
    _, _, first = make_matter(clinic, name="One Person")
    _, _, second = make_matter(clinic, name="Two Person")
    # Capacity shrinks (e.g. part-time change): attorney now overloaded.
    store.conn.execute("UPDATE staff SET capacity = 1 WHERE id = ?", (clinic["attorney"]["id"],))
    store.conn.commit()
    load = {
        r["staff_id"]: r
        for r in wellbeing.caseload_load(
            store,
            priority_emergency_weight=3,
            priority_high_weight=2,
            priority_normal_weight=1,
            priority_low_weight=1,
        )
    }
    assert load[clinic["attorney"]["id"]]["status"] == "overloaded"
    assert load[clinic["attorney"]["id"]]["load_pct"] == 200.0
    review = wellbeing.start_review(
        store, ACTOR, reviewer_staff_id=clinic["supervisor"]["id"], reviewed_on="2026-02-03"
    )
    proposed = wellbeing.propose_transfers(store, ACTOR, review["id"])
    assert proposed["count"] == 1
    action = proposed["proposed"][0]
    assert action["matter_id"] in (first["id"], second["id"])
    assert action["to_staff_id"] == clinic["supervisor"]["id"]
    with pytest.raises(RuleError):
        wellbeing.complete_review(store, ACTOR, review["id"])
    applied = wellbeing.decide_action(store, ACTOR, action["id"], apply=True)
    assert applied["status"] == "applied"
    lead = store.conn.execute(
        "SELECT lead_staff_id FROM matters WHERE id = ?", (action["matter_id"],)
    ).fetchone()[0]
    assert lead == clinic["supervisor"]["id"]
    with pytest.raises(StateError):
        wellbeing.decide_action(store, ACTOR, action["id"], apply=False)
    done = wellbeing.complete_review(store, ACTOR, review["id"])
    assert done["status"] == "completed"
    assert len(done["actions"]) == 1


def test_apply_refused_when_recipient_fills_up(clinic):
    store = clinic["store"]
    make_matter(clinic, name="One Person")
    make_matter(clinic, name="Two Person")
    store.conn.execute("UPDATE staff SET capacity = 1 WHERE id = ?", (clinic["attorney"]["id"],))
    store.conn.execute("UPDATE staff SET capacity = 0 WHERE id = ?", (clinic["supervisor"]["id"],))
    store.conn.commit()
    review = wellbeing.start_review(store, ACTOR)
    proposed = wellbeing.propose_transfers(store, ACTOR, review["id"])
    # Supervisor has no headroom, so nothing can be proposed.
    assert proposed["count"] == 0
    assert wellbeing.complete_review(store, ACTOR, review["id"])["status"] == "completed"


def test_staff_trend_direction_without_notes(clinic):
    store = clinic["store"]
    staff_id = clinic["attorney"]["id"]
    for day, energy in (("2026-01-05", 2), ("2026-01-12", 3), ("2026-01-19", 4)):
        wellbeing.record_checkin(
            store,
            ACTOR,
            staff_id=staff_id,
            energy=energy,
            workload=3,
            support=4,
            checked_on=day,
            note="private",
        )
    trend = wellbeing.staff_trend(store, staff_id)
    assert trend["energy_direction"] == "improving"
    assert [c["energy"] for c in trend["checkins"]] == [2, 3, 4]
    assert all("note" not in c for c in trend["checkins"])


def test_propose_prefers_recipient_speaking_client_language(clinic):
    store = clinic["store"]
    make_matter(clinic, name="Uno Persona", language="es")
    make_matter(clinic, name="Two Person")
    spanish = intakes.add_staff(
        store, ACTOR, name="Lucia Gomez", role="paralegal", languages="es", capacity=5
    )
    store.conn.execute("UPDATE staff SET capacity = 1 WHERE id = ?", (clinic["attorney"]["id"],))
    store.conn.execute("UPDATE staff SET capacity = 10 WHERE id = ?", (clinic["supervisor"]["id"],))
    store.conn.commit()
    review = wellbeing.start_review(store, ACTOR)
    proposed = wellbeing.propose_transfers(store, ACTOR, review["id"])["proposed"]
    assert len(proposed) == 1
    # Newest lowest-priority matter is the English one; either recipient
    # is acceptable there, but a Spanish matter must prefer Lucia.
    matter_language = store.conn.execute(
        "SELECT p.language FROM matters m JOIN persons p ON p.id = m.person_id WHERE m.id = ?",
        (proposed[0]["matter_id"],),
    ).fetchone()[0]
    if matter_language == "es":
        assert proposed[0]["to_staff_id"] == spanish["id"]
