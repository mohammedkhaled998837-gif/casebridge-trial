"""Emergency light test interval is the clinic's own choice.

Hand totals: last tested 2026-01-01, clinic interval 45 days, so the
next test is due 2026-02-15 (Jan has 31 days: 30 remaining + 15) and
the light is not overdue on 2026-02-10, where the invented 30-day
interval called it overdue. With a 20-day interval it is due
2026-01-21 and overdue on 2026-02-10.
"""

import pytest

from casebridge import emergency_lighting
from casebridge.cli import main
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_interval_is_clinic_choice(clinic):
    store = clinic["store"]
    emergency_lighting.add_light(store, ACTOR, code="EL-9", last_tested_on="2026-01-01")
    listed = emergency_lighting.list_lights(store, test_interval_days=45, as_of="2026-02-10")
    assert listed[0]["next_test_due_on"] == "2026-02-15"
    assert listed[0]["test_overdue"] is False
    report = emergency_lighting.emergency_lighting_report(
        store, test_interval_days=20, as_of="2026-02-10"
    )
    assert report["lights"][0]["next_test_due_on"] == "2026-01-21"
    assert report["totals"]["test_overdue"] == 1


def test_interval_refused_when_missing_or_wrong(clinic):
    store = clinic["store"]
    emergency_lighting.add_light(store, ACTOR, code="EL-10", last_tested_on="2026-01-01")
    with pytest.raises(TypeError, match="test_interval_days"):
        emergency_lighting.list_lights(store, as_of="2026-02-10")
    with pytest.raises(TypeError, match="test_interval_days"):
        emergency_lighting.emergency_lighting_report(store, as_of="2026-02-10")
    for bad in (0, -5, True, "45", 4.5):
        with pytest.raises(ValidationError, match="test_interval_days"):
            emergency_lighting.list_lights(store, test_interval_days=bad)


def test_cli_refuses_missing_interval_naming_field(tmp_path, capsys):
    db = tmp_path / "clinic.db"
    base = ["--db", str(db), "--actor", "Ana Ruiz", "--json"]
    assert main([*base, "init"]) == 0
    capsys.readouterr()
    for command in ("emergency-light-list", "report-emergency-lighting"):
        with pytest.raises(SystemExit) as refused:
            main([*base, command])
        assert refused.value.code == 2
        assert "--test-interval-days" in capsys.readouterr().err


def test_health_counter_uses_no_invented_interval(clinic):
    from datetime import date, timedelta

    from casebridge import observability

    store = clinic["store"]
    tested = (date.today() - timedelta(days=40)).isoformat()
    emergency_lighting.add_light(store, ACTOR, code="EL-11", last_tested_on=tested)
    emergency_lighting.add_light(store, ACTOR, code="EL-12")
    health = observability.health(store)
    # Overdue needs the clinic's stated interval; health counts only
    # the never-tested fact, never an invented 30-day judgement.
    assert "emergency_lights_test_overdue" not in health
    assert health["emergency_lights_never_tested"] == 1
