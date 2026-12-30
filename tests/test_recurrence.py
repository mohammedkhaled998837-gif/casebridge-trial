"""Recurring deadline rules: cadence, chains, limits, generation."""

import json
from datetime import date

import pytest
from conftest import ACTOR, make_matter

from casebridge import matters, recurrence
from casebridge.cli import main
from casebridge.errors import RuleError, StateError


def monthly_rule(clinic, matter, **overrides):
    kwargs = {
        "matter_id": matter["id"],
        "title": "Monthly status check",
        "kind": "follow_up",
        "interval_days": 30,
        "anchor_on": "2026-01-15",
    }
    kwargs.update(overrides)
    return recurrence.create_rule(clinic["store"], ACTOR, **kwargs)


def test_occurrence_due_cadence():
    assert recurrence.occurrence_due(date(2026, 1, 15), 30, 1) == date(2026, 1, 15)
    assert recurrence.occurrence_due(date(2026, 1, 15), 30, 3) == date(2026, 3, 16)


def test_create_rule_spawns_first_occurrence(clinic):
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter)
    assert rule["status"] == "active"
    assert rule["occurrences_created"] == 1
    first = rule["occurrences"][0]
    assert first["occurrence"] == 1
    assert first["due_on"] == "2026-01-15"
    assert first["parent_deadline_id"] is None
    assert rule["next_due_on"] == "2026-01-15"


def test_resolving_occurrence_chains_next_on_cadence(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter)
    first = rule["occurrences"][0]
    # Resolved late: next due still anchors to cadence, not completion.
    resolved = matters.resolve_deadline(store, ACTOR, first["id"], outcome="done", on="2026-01-25")
    nxt = resolved["next_occurrence"]
    assert nxt["occurrence"] == 2
    assert nxt["due_on"] == "2026-02-14"
    assert nxt["parent_deadline_id"] == first["id"]
    chain = recurrence.chain_for_deadline(store, nxt["id"])
    assert [c["occurrence"] for c in chain] == [1, 2]


def test_max_occurrences_ends_rule(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter, max_occurrences=2)
    first = rule["occurrences"][0]
    resolved = matters.resolve_deadline(store, ACTOR, first["id"], outcome="done", on="2026-01-15")
    second = resolved["next_occurrence"]
    resolved2 = matters.resolve_deadline(
        store, ACTOR, second["id"], outcome="done", on="2026-02-14"
    )
    assert resolved2["next_occurrence"] is None
    assert recurrence.get_rule(store, rule["id"])["status"] == "ended"


def test_end_date_limits_generation(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter, end_on="2026-03-01")
    result = recurrence.generate_due(store, ACTOR, until="2026-12-31")
    # Occurrences: Jan 15, Feb 14; Mar 16 is past end_on.
    assert result["count"] == 1
    assert recurrence.get_rule(store, rule["id"])["occurrences_created"] == 2


def test_generate_due_catch_up_is_idempotent(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter, interval_days=7)
    first_run = recurrence.generate_due(store, ACTOR, until="2026-02-15")
    assert first_run["count"] == 4  # Jan 22, 29, Feb 5, 12 (first already existed)
    second_run = recurrence.generate_due(store, ACTOR, until="2026-02-15")
    assert second_run["count"] == 0
    detail = recurrence.get_rule(store, rule["id"])
    assert detail["occurrences_created"] == 5
    parents = [o["parent_deadline_id"] for o in detail["occurrences"]]
    assert parents[0] is None
    assert all(parents[i] == detail["occurrences"][i - 1]["id"] for i in range(1, 5))


def test_paused_rule_does_not_chain_or_generate(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter)
    recurrence.pause_rule(store, ACTOR, rule["id"])
    first = rule["occurrences"][0]
    resolved = matters.resolve_deadline(store, ACTOR, first["id"], outcome="done", on="2026-01-15")
    assert resolved["next_occurrence"] is None
    assert recurrence.generate_due(store, ACTOR, until="2026-06-01")["count"] == 0
    recurrence.resume_rule(store, ACTOR, rule["id"])
    assert recurrence.generate_due(store, ACTOR, until="2026-03-31")["count"] == 2
    with pytest.raises(StateError, match="cannot move to active"):
        recurrence.resume_rule(store, ACTOR, rule["id"])
    recurrence.end_rule(store, ACTOR, rule["id"])
    with pytest.raises(StateError, match="cannot move to paused"):
        recurrence.pause_rule(store, ACTOR, rule["id"])


def test_reopen_generates_occurrence_skipped_while_closed_once(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    rule = monthly_rule(clinic, matter)
    first = rule["occurrences"][0]

    def close_and_resolve(deadline_id, on):
        matters.close_matter(
            store,
            ACTOR,
            matter["id"],
            closed_on=on,
            reason="settled",
            force_reason="client withdrew",
        )
        resolved = matters.resolve_deadline(store, ACTOR, deadline_id, outcome="done", on=on)
        # Closed matter: the chain spawn is skipped, not queued.
        assert resolved["next_occurrence"] is None

    close_and_resolve(first["id"], "2026-01-20")
    assert recurrence.get_rule(store, rule["id"])["occurrences_created"] == 1

    reopened = matters.reopen_matter(store, ACTOR, matter["id"], reason="client returned")
    assert reopened["pending_deadlines"] == 1
    detail = recurrence.get_rule(store, rule["id"])
    assert [o["occurrence"] for o in detail["occurrences"]] == [1, 2]
    second = detail["occurrences"][1]
    assert second["due_on"] == "2026-02-14"
    assert second["status"] == "pending"
    assert second["parent_deadline_id"] == first["id"]
    # Catch-up generation agrees the occurrence already exists.
    assert recurrence.generate_due(store, ACTOR, until="2026-02-14")["count"] == 0

    # Closing and reopening again with occurrence 2 still pending
    # must not duplicate it.
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="settled again",
        force_reason="client withdrew",
    )
    matters.reopen_matter(store, ACTOR, matter["id"], reason="client returned again")
    detail = recurrence.get_rule(store, rule["id"])
    assert [o["occurrence"] for o in detail["occurrences"]] == [1, 2]

    # A later occurrence resolved while closed likewise spawns exactly
    # one next occurrence on reopen.
    close_and_resolve(second["id"], "2026-02-14")
    matters.reopen_matter(store, ACTOR, matter["id"], reason="client returned once more")
    detail = recurrence.get_rule(store, rule["id"])
    assert [o["occurrence"] for o in detail["occurrences"]] == [1, 2, 3]
    assert detail["occurrences"][2]["parent_deadline_id"] == second["id"]


def test_reopen_respects_rule_limits_and_pause(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    capped = monthly_rule(clinic, matter, max_occurrences=1)
    paused = monthly_rule(clinic, matter, title="Paused check")
    recurrence.pause_rule(store, ACTOR, paused["id"])
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-01-20",
        reason="settled",
        force_reason="client withdrew",
    )
    for rule in (capped, paused):
        matters.resolve_deadline(
            store, ACTOR, rule["occurrences"][0]["id"], outcome="done", on="2026-01-20"
        )
    matters.reopen_matter(store, ACTOR, matter["id"], reason="client returned")
    # The capped rule ends instead of spawning past its limit; the
    # paused rule stays paused with no new occurrence.
    assert recurrence.get_rule(store, capped["id"])["occurrences_created"] == 1
    assert recurrence.get_rule(store, capped["id"])["status"] == "ended"
    assert recurrence.get_rule(store, paused["id"])["occurrences_created"] == 1
    assert recurrence.get_rule(store, paused["id"])["status"] == "paused"


def test_rule_validation(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    with pytest.raises(RuleError, match="end_on cannot be before anchor_on"):
        monthly_rule(clinic, matter, end_on="2026-01-01")
    with pytest.raises(Exception, match="interval_days must be between"):
        monthly_rule(clinic, matter, interval_days=0)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="settled",
        force_reason="client withdrew",
    )
    with pytest.raises(StateError, match="closed"):
        monthly_rule(clinic, matter)


def test_one_off_deadline_has_no_chain(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    deadline = matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="One-off filing",
        kind="filing",
        due_on="2026-02-01",
    )
    resolved = matters.resolve_deadline(
        store, ACTOR, deadline["id"], outcome="done", on="2026-01-30"
    )
    assert resolved["next_occurrence"] is None
    assert len(recurrence.chain_for_deadline(store, deadline["id"])) == 1


def test_cli_deadline_rule_flow(tmp_path, capsys):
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
    assert (
        main(
            [
                *base,
                "intake-accept",
                "1",
                "--title",
                "Sam matter",
                "--opened-on",
                "2026-01-06",
                "--lead-staff-id",
                "1",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                *base,
                "deadline-rule-add",
                "--matter-id",
                "1",
                "--title",
                "Monthly check",
                "--kind",
                "follow_up",
                "--interval-days",
                "30",
                "--anchor-on",
                "2026-01-15",
                "--max-occurrences",
                "3",
            ]
        )
        == 0
    )
    rule = json.loads(capsys.readouterr().out)
    assert rule["occurrences_created"] == 1
    assert main([*base, "deadline-generate", "--until", "2026-04-01"]) == 0
    generated = json.loads(capsys.readouterr().out)
    assert generated["count"] == 2  # capped at 3 occurrences total
    assert main(["--db", db, "--json", "deadline-rule-list", "--matter-id", "1"]) == 0
    rules = json.loads(capsys.readouterr().out)
    assert rules[0]["occurrences_created"] == 3
