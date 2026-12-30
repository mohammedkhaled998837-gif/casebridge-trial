"""Country gate: user chooses country; named limits actually apply."""

from dataclasses import replace

from conftest import CHOICES

from casebridge import air_quality, attention, screen, settings
from tests.conftest import ACTOR


def test_screen_country_not_prefilled(tmp_path):
    page = screen.Screen(str(tmp_path / "db.sqlite"), str(tmp_path / "choices.json")).page()
    assert 'value="United Kingdom"' not in page
    assert 'name="country"' in page


def test_attention_applies_named_country_co2_limit(clinic):
    store, staff = clinic["store"], clinic["attorney"]["id"]
    monitor = air_quality.add_monitor(store, ACTOR, code="air-1", last_calibrated_on="2026-01-01")
    air_quality.record_reading(
        store,
        ACTOR,
        monitor["id"],
        recorded_by_staff_id=staff,
        co2_ppm=1200,
        recorded_on="2026-01-10",
        occupancy=5,
        ventilation_action="opened windows",
    )
    strict = replace(settings.UNITED_KINGDOM, country="Testland", co2_action_ppm=900)
    flagged = attention.attention_report(store, as_of="2026-01-11", choices=CHOICES, country=strict)
    air_items = [i for i in flagged["items"] if i["area"] == "air_quality"]
    assert len(air_items) == 1
    assert "Testland" in air_items[0]["message"] and "900" in air_items[0]["message"]
    assert flagged["country"] == "Testland" and flagged["co2_action_ppm"] == 900

    uk = attention.attention_report(
        store, as_of="2026-01-11", choices=CHOICES, country=settings.UNITED_KINGDOM
    )
    assert [i for i in uk["items"] if i["area"] == "air_quality"] == []
    assert uk["country"] == "United Kingdom" and uk["co2_action_ppm"] == 1500
