"""The morning list works in USD. Staff travel is a separate matter cost."""

import json

import pytest

from casebridge import (
    air_quality,
    attention,
    disbursements,
    matters,
    reports,
    scheduling,
    travel,
    water_safety,
)
from casebridge.cli import main
from tests.conftest import ACTOR, CHOICES, make_matter


def test_matter_travel_is_paid_once_and_only_on_its_payment_day(clinic, desk_on):
    desk_on("2026-11-30")
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    staff = clinic["attorney"]["id"]
    supervisor = clinic["supervisor"]["id"]
    decision = dict(decision="approved", decided_by_staff_id=supervisor, choices=CHOICES)
    fee = disbursements.request_disbursement(
        store,
        ACTOR,
        matter_id=matter["id"],
        amount_cents=12000,
        description="fee",
        requested_by_staff_id=staff,
    )
    disbursements.decide_disbursement(store, ACTOR, fee["id"], **decision)
    disbursements.pay_disbursement(store, ACTOR, fee["id"])
    bus = disbursements.submit_expense_claim(
        store,
        ACTOR,
        person_id=person["id"],
        matter_id=matter["id"],
        description="bus",
        amount_cents=1860,
        choices=CHOICES,
    )
    disbursements.decide_expense_claim(store, ACTOR, bus["id"], **decision)
    disbursements.pay_expense_claim(store, ACTOR, bus["id"])
    trip = travel.add_claim(
        store,
        ACTOR,
        staff_id=staff,
        reference="TR1",
        purpose="court",
        travelled_on="2026-11-18",
        distance_km=37,
        rate_cents_per_km=45,
        other_costs_cents=420,
        matter_id=matter["id"],
    )
    travel.submit_claim(store, ACTOR, trip["id"])
    travel.decide_claim(store, ACTOR, trip["id"], decision="approved", approver_staff_id=supervisor)
    desk_on("2026-12-11")
    travel.pay_claim(store, ACTOR, trip["id"])
    other = travel.add_claim(
        store,
        ACTOR,
        staff_id=staff,
        reference="TR2",
        purpose="training",
        travelled_on="2026-11-18",
        distance_km=10,
        rate_cents_per_km=45,
    )
    travel.submit_claim(store, ACTOR, other["id"])
    travel.decide_claim(
        store, ACTOR, other["id"], decision="approved", approver_staff_id=supervisor
    )
    travel.pay_claim(store, ACTOR, other["id"])
    before = disbursements.matter_cost_summary(store, matter_id=matter["id"], as_of="2026-11-30")
    assert before["totals"]["total_paid_cents"] == 13860
    assert before["totals"]["travel_pending_cents"] == 2085
    costs = disbursements.matter_cost_summary(store, matter_id=matter["id"])
    assert [c["reference"] for c in costs["travel_claims"]] == ["TR1"]
    # 37 x 0.45 + 4.20 = 20.85. 120 + 18.60 + 20.85 = 159.45.
    assert costs["totals"]["travel_paid_cents"] == 2085
    assert costs["totals"]["total_paid_cents"] == 15945


def test_morning_retains_local_flags_without_national_limits(clinic, capsys, monkeypatch, desk_on):
    desk_on("2026-12-11")
    monkeypatch.delenv("CASEBRIDGE_COUNTRY", raising=False)
    store = clinic["store"]
    monitor = air_quality.add_monitor(store, ACTOR, code="AIR", last_calibrated_on="2026-11-01")
    air_quality.record_reading(
        store,
        ACTOR,
        monitor["id"],
        co2_ppm=1800,
        recorded_by_staff_id=clinic["attorney"]["id"],
        ventilation_action="opened window",
    )
    assert air_quality.air_report(store, as_of="2026-11-30")["monitors"][0]["readings"] == 0
    args = ["--db", str(store.path), "--currency", "USD", "--json"]

    def run(*cmd):
        assert main([*args, *cmd]) == 0
        return json.loads(capsys.readouterr().out)

    morning = ["report-attention", "--choices-file", "examples/workday/clinic-choices.json"]
    uk = run("--country", "United Kingdom", *morning)
    assert any("1500ppm" in i["message"] for i in uk["items"])
    for options in ([], ["--country", "Other"]):
        report = run(*options, *morning)
        assert "co2_action_ppm" in report["omitted_limits"]
        assert not any("1500" in i["message"] for i in report["items"])
    for command, field in (
        ("report-water", "cold_water_below_c"),
        ("report-air", "co2_action_ppm"),
        ("report-rota", "daily_rest_minutes"),
        ("report-fuel-tanks", "oil_bund_percent"),
    ):
        assert field in run(command)["omitted_limits"]
    air = run("report-air")
    assert air["monitors"][0]["latest_co2_ppm"] == 1800
    assert not air["poor_air"]
    air_quality.add_monitor(store, ACTOR, code="LATE", last_calibrated_on="2025-01-01")
    assert any("LATE" in i["message"] for i in run(*morning)["items"])


def test_mileage_rate_help_is_explicit(capsys):
    with pytest.raises(SystemExit) as exit_code:
        main(["travel-claim-add", "--help"])
    assert exit_code.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert "integer minor units per km" in help_text
    assert "45 means 0.45" in help_text


def test_deadlines_and_case_status_stay_in_their_month(clinic, desk_on):
    store = clinic["store"]
    nov = "2026-11-30"
    desk_on(nov)
    person, _, matter = make_matter(clinic)
    staff = clinic["attorney"]["id"]
    appt = scheduling.book_appointment(
        store,
        ACTOR,
        matter_id=matter["id"],
        person_id=person["id"],
        staff_id=staff,
        purpose="Review",
        starts_at="2026-12-11T07:00:00+00:00",
        ends_at="2026-12-11T08:00:00+00:00",
        max_appointment_hours=4,
    )
    referral = scheduling.add_referral(
        store,
        ACTOR,
        matter_id=matter["id"],
        organisation="Partner",
        reason="Advice",
        sent_on="2026-11-28",
        follow_up_on=nov,
    )
    assert not reports.deadline_report(store, today=nov, within_days=14)["overdue"]
    deadline = matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="Reply",
        kind="filing",
        due_on="2026-11-29",
        owner_id=staff,
    )

    def snapshot(day):
        return (
            reports.summary(store, today=day),
            reports.deadline_report(store, today=day, within_days=14),
            reports.referral_aging(store, today=day),
            [
                item
                for item in attention.attention_report(store, as_of=day, choices=CHOICES)["items"]
                if item["area"] in ("referrals", "deadlines")
            ],
        )

    before = snapshot(nov)
    assert before[0]["deadlines_overdue"] == 1 and len(before[3]) == 2
    assert before[1]["overdue"][0]["days_until_due"] == -1
    assert before[0]["appointments_scheduled"] == before[0]["referrals_open"] == 1
    desk_on("2026-12-11")
    matters.resolve_deadline(store, ACTOR, deadline["id"], outcome="done", on="2026-12-11")
    scheduling.resolve_appointment(store, ACTOR, appt["id"], outcome="completed")
    scheduling.update_referral(store, ACTOR, referral["id"], status="completed", outcome="Done")
    matters.hold_matter(store, ACTOR, matter["id"], reason="Review")
    assert snapshot(nov) == before
    after = snapshot("2026-12-11")
    assert not after[1]["overdue"] and not after[2] and not after[3]
    assert after[0]["appointments_scheduled"] == after[0]["referrals_open"] == 0


def test_water_flush_rule_works_without_a_national_temperature_rule(clinic, desk_on):
    desk_on("2026-11-30")
    store = clinic["store"]
    outlet = water_safety.add_outlet(store, ACTOR, code="HOT", kind="hot_tap")
    common = dict(checked_by_staff_id=clinic["attorney"]["id"], minimum_flush_minutes=2)
    reading = water_safety.record_check(
        store, ACTOR, outlet["id"], **common, flushed_minutes=3, temperature_tenths=400
    )
    assert reading["verdict"] == "unassessed"
    before = water_safety.water_report(store)
    assert not before["out_of_service"] and not before["overdue"]
    desk_on("2026-12-11")
    failed = water_safety.record_check(
        store, ACTOR, outlet["id"], **common, flushed_minutes=1, action_detail="Isolated"
    )
    assert failed["verdict"] == "fail"
    assert water_safety.water_report(store)["out_of_service"][0]["code"] == "HOT"
    assert water_safety.water_report(store, as_of="2026-11-30") == before
