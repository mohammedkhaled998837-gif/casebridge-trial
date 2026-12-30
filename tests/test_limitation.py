"""Limitation diary: bands, acknowledgement, escalation, supersede chain."""

import pytest

from casebridge import limitation
from casebridge.errors import StateError, ValidationError
from tests.conftest import ACTOR, make_matter


def _entry(clinic, matter_id, key_date="2026-06-01", **kw):
    kw.setdefault("owner_staff_id", clinic["attorney"]["id"])
    kw.setdefault("warning_days", "90,30,7")
    return limitation.add_entry(
        clinic["store"],
        ACTOR,
        matter_id=matter_id,
        label="Key date on file",
        key_date=key_date,
        source_note="Entered from file note",
        **kw,
    )


def test_bands_and_warning_windows(clinic):
    _, _, matter = make_matter(clinic)
    entry = _entry(clinic, matter["id"])
    assert entry["warning_offsets"] == [90, 30, 7]
    listed = limitation.list_entries(clinic["store"], as_of="2026-01-01")
    assert listed[0]["band"] == "watch" and listed[0]["days_remaining"] == 151
    assert listed[0]["next_warning_on"] == "2026-03-03"
    assert limitation.list_entries(clinic["store"], as_of="2026-04-15")[0]["band"] == "warning"
    assert limitation.list_entries(clinic["store"], as_of="2026-05-28")[0]["band"] == "critical"
    overdue = limitation.list_entries(clinic["store"], as_of="2026-06-02")[0]
    assert overdue["band"] == "overdue" and overdue["days_remaining"] == -1
    assert overdue["next_warning_on"] is None


def test_warning_offsets_are_clinic_choice_never_invented(clinic):
    _, _, matter = make_matter(clinic)
    with pytest.raises(TypeError, match="warning_days"):
        limitation.add_entry(
            clinic["store"],
            ACTOR,
            matter_id=matter["id"],
            label="Key date on file",
            key_date="2026-09-01",
            source_note="Entered from file note",
        )
    with pytest.raises(ValidationError, match="warning_days.*clinic"):
        limitation.add_entry(
            clinic["store"],
            ACTOR,
            matter_id=matter["id"],
            label="Key date on file",
            key_date="2026-09-01",
            source_note="Entered from file note",
            warning_days=None,
        )
    assert limitation.list_entries(clinic["store"]) == []
    entry = _entry(clinic, matter["id"], key_date="2026-09-01", warning_days="45,10")
    assert entry["warning_offsets"] == [45, 10]
    listed = limitation.list_entries(clinic["store"], as_of="2026-07-01")
    assert listed[0]["next_warning_on"] == "2026-07-18"


def test_warning_days_validation(clinic):
    _, _, matter = make_matter(clinic)
    with pytest.raises(ValidationError):
        _entry(clinic, matter["id"], warning_days="soon")
    with pytest.raises(ValidationError):
        _entry(clinic, matter["id"], warning_days="")
    with pytest.raises(ValidationError):
        _entry(clinic, matter["id"], warning_days="99999")
    entry = _entry(clinic, matter["id"], warning_days="7,7,30")
    assert entry["warning_days"] == "30,7"


def test_acknowledgement_clears_escalation(clinic):
    _, _, matter = make_matter(clinic)
    entry = _entry(clinic, matter["id"], key_date="2026-02-01")
    report = limitation.diary_report(clinic["store"], as_of="2026-01-28")
    assert report["totals"]["escalated"] == 1
    assert report["totals"]["unacknowledged"] == 1
    acked = limitation.acknowledge_entry(
        clinic["store"],
        ACTOR,
        entry["id"],
        staff_id=clinic["attorney"]["id"],
        on="2026-01-28",
        note="Diary checked with supervisor",
    )
    assert acked["last_acknowledged_on"] == "2026-01-28" and not acked["escalated"]
    report = limitation.diary_report(clinic["store"], as_of="2026-01-28")
    assert report["totals"]["escalated"] == 0 and report["totals"]["critical"] == 1
    assert report["open_by_owner"] == {str(clinic["attorney"]["id"]): 1}
    assert report["next_key_date"] == "2026-02-01"


def test_resolve_requires_note_and_blocks_reack(clinic):
    _, _, matter = make_matter(clinic)
    entry = _entry(clinic, matter["id"])
    with pytest.raises(ValidationError):
        limitation.resolve_entry(clinic["store"], ACTOR, entry["id"], to_status="actioned")
    done = limitation.resolve_entry(
        clinic["store"],
        ACTOR,
        entry["id"],
        to_status="actioned",
        on="2026-05-01",
        close_note="Protective step recorded on file",
    )
    assert done["status"] == "actioned" and done["band"] == "actioned"
    with pytest.raises(StateError):
        limitation.acknowledge_entry(clinic["store"], ACTOR, entry["id"])
    with pytest.raises(StateError):
        limitation.resolve_entry(
            clinic["store"], ACTOR, entry["id"], to_status="closed", close_note="again"
        )


def test_supersede_keeps_chain(clinic):
    _, _, matter = make_matter(clinic)
    entry = _entry(clinic, matter["id"], key_date="2026-06-01")
    with pytest.raises(ValidationError):
        limitation.supersede_entry(clinic["store"], ACTOR, entry["id"], key_date="2026-07-01")
    replacement = limitation.supersede_entry(
        clinic["store"],
        ACTOR,
        entry["id"],
        key_date="2026-07-01",
        source_note="Corrected from court letter on file",
    )
    assert replacement["supersedes_id"] == entry["id"]
    assert replacement["label"] == entry["label"]
    old = limitation.list_entries(clinic["store"], status="superseded")
    assert len(old) == 1 and "superseded by" in old[0]["close_note"]
    with pytest.raises(StateError):
        limitation.supersede_entry(
            clinic["store"], ACTOR, entry["id"], key_date="2026-08-01", source_note="x"
        )
