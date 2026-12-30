"""Waitlist triage: ranking, aging, offers, expiry, acceptance."""

import inspect
import json
from datetime import date

import pytest
from conftest import ACTOR, CHOICES, make_matter, make_person

from casebridge import intakes, waitlist
from casebridge.cli import main
from casebridge.errors import RuleError, StateError, ValidationError


def screened_intake(
    clinic, name, *, urgency="normal", income=100_000, adverse=(), received_on="2026-01-05"
):
    store = clinic["store"]
    person = make_person(store, name=name, income=income)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Needs help",
        urgency=urgency,
        received_on=received_on,
        adverse_parties=list(adverse),
    )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    return intake


def test_triage_score_components_and_aging_cap():
    score = waitlist.triage_score(
        urgency="high",
        eligibility="within",
        enqueued_on=date(2026, 1, 1),
        as_of=date(2026, 1, 31),
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert score == {
        "score": 60 + 60 + 10,
        "urgency_points": 60,
        "aging_points": 60,
        "eligibility_points": 10,
        "days_waited": 30,
    }
    capped = waitlist.triage_score(
        urgency="low",
        eligibility="over",
        enqueued_on=date(2025, 1, 1),
        as_of=date(2026, 1, 1),
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert capped["aging_points"] == 90 * 2
    assert capped["score"] == 10 + 180 - 20


def test_enqueue_requires_screened_intake_and_rejects_duplicates(clinic):
    store = clinic["store"]
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="x",
        received_on="2026-01-05",
    )
    with pytest.raises(StateError, match="screen it before waitlisting"):
        waitlist.enqueue(
            store,
            ACTOR,
            intake_id=intake["id"],
            enqueued_on="2026-01-06",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
    intakes.screen_intake(
        store, ACTOR, intake["id"], screener_id=clinic["attorney"]["id"], choices=CHOICES
    )
    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert entry["queue"] == "housing"
    assert entry["status"] == "waiting"
    with pytest.raises(RuleError, match="already on the waitlist"):
        waitlist.enqueue(
            store,
            ACTOR,
            intake_id=intake["id"],
            enqueued_on="2026-01-07",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )


def test_aging_lets_long_waiting_normal_outrank_new_high(clinic):
    store = clinic["store"]
    old = screened_intake(clinic, "Old Normal", urgency="normal", received_on="2026-01-01")
    new = screened_intake(clinic, "New High", urgency="high")
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=old["id"],
        enqueued_on="2026-01-01",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=new["id"],
        enqueued_on="2026-02-15",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    ranked = waitlist.list_waitlist(
        store,
        queue="housing",
        as_of="2026-02-15",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    # Old: 30 + 45*2 + 10 = 130. New: 60 + 0 + 10 = 70.
    assert [e["person_name"] for e in ranked] == ["Old Normal", "New High"]
    assert ranked[0]["score"] == 130
    assert ranked[0]["position"] == 1
    assert ranked[1]["days_waited"] == 0


def test_offer_next_skips_conflict_hits(clinic):
    store = clinic["store"]
    make_matter(clinic, name="Existing Client")
    blocked = screened_intake(
        clinic, "Blocked Emergency", urgency="emergency", adverse=["Existing Client"]
    )
    clear = screened_intake(clinic, "Clear Normal", urgency="normal")
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=blocked["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=clear["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    offer = waitlist.offer_next(
        store,
        ACTOR,
        queue="housing",
        offered_on="2026-01-10",
        valid_days=7,
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert offer["person_name"] == "Clear Normal"
    assert offer["status"] == "offered"
    assert offer["offer_expires_on"] == "2026-01-17"
    assert offer["skipped"][0]["reason"] == "conflict check has a hit"
    # Blocked entry remains waiting, not dropped.
    waiting = waitlist.list_waitlist(
        store,
        status="waiting",
        as_of="2026-01-10",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert [e["person_name"] for e in waiting] == ["Blocked Emergency"]


def test_offer_expiry_returns_to_waiting_with_aging_credit(clinic):
    store = clinic["store"]
    intake = screened_intake(clinic, "Patient Person", received_on="2026-01-01")
    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-01",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    waitlist.offer_next(
        store,
        ACTOR,
        offered_on="2026-01-02",
        valid_days=7,
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    # Not yet lapsed on the expiry date itself.
    assert waitlist.expire_offers(store, ACTOR, as_of="2026-01-09")["count"] == 0
    result = waitlist.expire_offers(store, ACTOR, as_of="2026-01-10")
    assert result["expired_entry_ids"] == [entry["id"]]
    ranked = waitlist.list_waitlist(
        store,
        as_of="2026-01-10",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert ranked[0]["status"] == "waiting"
    assert ranked[0]["enqueued_on"] == "2026-01-01"
    assert ranked[0]["days_waited"] == 9


def test_accept_offer_opens_matter_and_marks_entry(clinic):
    store = clinic["store"]
    intake = screened_intake(clinic, "Offered Person")
    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    with pytest.raises(StateError, match="not offered"):
        waitlist.accept_offer(
            store,
            ACTOR,
            entry["id"],
            title="Matter",
            opened_on="2026-01-07",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
    waitlist.offer_next(
        store,
        ACTOR,
        offered_on="2026-01-07",
        valid_days=7,
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    with pytest.raises(StateError, match="expired"):
        waitlist.accept_offer(
            store,
            ACTOR,
            entry["id"],
            title="Matter",
            opened_on="2026-01-20",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
    result = waitlist.accept_offer(
        store,
        ACTOR,
        entry["id"],
        title="Offered matter",
        opened_on="2026-01-10",
        lead_staff_id=clinic["attorney"]["id"],
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert result["status"] == "accepted"
    assert result["matter"]["title"] == "Offered matter"
    assert result["matter"]["documents"]  # checklist created by acceptance


def test_remove_entry_requires_reason_and_waiting_state(clinic):
    store = clinic["store"]
    intake = screened_intake(clinic, "Leaving Person")
    entry = waitlist.enqueue(
        store,
        ACTOR,
        intake_id=intake["id"],
        enqueued_on="2026-01-06",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    with pytest.raises(RuleError, match="requires a reason"):
        waitlist.remove_entry(
            store,
            ACTOR,
            entry["id"],
            reason="  ",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
    removed = waitlist.remove_entry(
        store,
        ACTOR,
        entry["id"],
        reason="moved away",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    assert removed["status"] == "removed"
    assert removed["decision_reason"] == "moved away"
    with pytest.raises(StateError, match="cannot remove"):
        waitlist.remove_entry(
            store,
            ACTOR,
            entry["id"],
            reason="again",
            aging_points_per_day=2,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )


def test_waitlist_report_counts_and_longest_wait(clinic):
    store = clinic["store"]
    first = screened_intake(clinic, "First", urgency="low", received_on="2026-01-01")
    second = screened_intake(clinic, "Second", urgency="emergency")
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=first["id"],
        enqueued_on="2026-01-01",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    waitlist.enqueue(
        store,
        ACTOR,
        intake_id=second["id"],
        enqueued_on="2026-01-20",
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    waitlist.offer_next(
        store,
        ACTOR,
        offered_on="2026-01-21",
        valid_days=7,
        aging_points_per_day=2,
        aging_cap_days=90,
        eligibility_within_points=10,
        eligibility_borderline_points=0,
        eligibility_over_points=-20,
        eligibility_unassessed_points=0,
        urgency_low_points=10,
        urgency_normal_points=30,
        urgency_high_points=60,
        urgency_emergency_points=100,
    )
    report = waitlist.waitlist_report(store, as_of="2026-01-31")
    assert len(report) == 1
    row = report[0]
    assert row["queue"] == "housing"
    assert row["waiting"] == 1
    assert row["offered"] == 1
    assert row["longest_wait_days"] == 30


def test_cli_waitlist_flow(tmp_path, capsys):
    db = str(tmp_path / "clinic.db")
    base = ["--db", db, "--actor", "Ana", "--json"]
    assert main([*base, "init"]) == 0
    assert (
        main(
            [
                *base,
                "staff-add",
                "--name",
                "Ana",
                "--role",
                "attorney",
                "--languages",
                "en",
                "--capacity",
                "20",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                *base,
                "person-add",
                "--name",
                "Sam",
                "--language",
                "en",
                "--household-size",
                "2",
                "--monthly-income-cents",
                "1000",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                *base,
                "intake-add",
                "--person-id",
                "1",
                "--issue",
                "housing",
                "--summary",
                "help",
                "--received-on",
                "2026-01-05",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                *base,
                "intake-screen",
                "1",
                "--screener-id",
                "1",
                "--choices-file",
                "examples/workday/clinic-choices.json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                *base,
                "waitlist-add",
                "--intake-id",
                "1",
                "--enqueued-on",
                "2026-01-06",
                "--aging-points-per-day",
                "2",
                "--aging-cap-days",
                "90",
                "--eligibility-within-points",
                "10",
                "--eligibility-borderline-points",
                "0",
                "--eligibility-over-points",
                "-20",
                "--eligibility-unassessed-points",
                "0",
                "--urgency-low-points",
                "10",
                "--urgency-normal-points",
                "30",
                "--urgency-high-points",
                "60",
                "--urgency-emergency-points",
                "100",
            ]
        )
        == 0
    )
    entry = json.loads(capsys.readouterr().out)
    assert entry["queue"] == "housing"
    assert (
        main(
            [
                *base,
                "waitlist-offer-next",
                "--offered-on",
                "2026-01-07",
                "--valid-days",
                "7",
                "--aging-points-per-day",
                "2",
                "--aging-cap-days",
                "90",
                "--eligibility-within-points",
                "10",
                "--eligibility-borderline-points",
                "0",
                "--eligibility-over-points",
                "-20",
                "--eligibility-unassessed-points",
                "0",
                "--urgency-low-points",
                "10",
                "--urgency-normal-points",
                "30",
                "--urgency-high-points",
                "60",
                "--urgency-emergency-points",
                "100",
            ]
        )
        == 0
    )
    offer = json.loads(capsys.readouterr().out)
    assert offer["status"] == "offered"
    assert main(["--db", db, "--json", "report-waitlist", "--as-of", "2026-01-08"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report[0]["offered"] == 1


def test_weight_parameters_stay_named_in_public_signatures(clinic):
    """The shared weights declaration keeps the original contract.

    Every operation still names the ten clinic weights, in order,
    keyword-only and required, and validation order is unchanged:
    a blank actor is refused before an out-of-range weight.
    """
    weight_names = [
        "aging_points_per_day",
        "aging_cap_days",
        "eligibility_within_points",
        "eligibility_borderline_points",
        "eligibility_over_points",
        "eligibility_unassessed_points",
        "urgency_low_points",
        "urgency_normal_points",
        "urgency_high_points",
        "urgency_emergency_points",
    ]
    for operation in (
        waitlist.enqueue,
        waitlist.list_waitlist,
        waitlist.offer_next,
        waitlist.accept_offer,
        waitlist.remove_entry,
        waitlist.triage_score,
    ):
        parameters = inspect.signature(operation).parameters
        weights = [parameters[name] for name in weight_names]
        assert [parameter.name for parameter in weights] == weight_names
        assert all(
            parameter.kind is inspect.Parameter.KEYWORD_ONLY
            and parameter.default is inspect.Parameter.empty
            and parameter.annotation is int
            for parameter in weights
        )
    with pytest.raises(ValidationError, match="actor"):
        waitlist.enqueue(
            clinic["store"],
            "",
            intake_id=1,
            enqueued_on="2026-01-06",
            aging_points_per_day=1001,
            aging_cap_days=90,
            eligibility_within_points=10,
            eligibility_borderline_points=0,
            eligibility_over_points=-20,
            eligibility_unassessed_points=0,
            urgency_low_points=10,
            urgency_normal_points=30,
            urgency_high_points=60,
            urgency_emergency_points=100,
        )
