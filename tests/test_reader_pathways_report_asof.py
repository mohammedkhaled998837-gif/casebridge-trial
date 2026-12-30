"""Past-day pathways report stands on that day.

Hand numbers: one active housing pathway, target 30 days. A use
started 2026-03-02 completes 2026-04-11, which is 40 days, with a
deviation; a second use starts 2026-04-20 and stays in progress.
On 2026-03-31 the report must show one use, none completed, one in
progress, no deviations and no mean, before and after the April
events. On 2026-04-30 it shows two uses, one completed, one in
progress, one deviation, mean 40.0 days and 0.0% within the 30-day
target.
"""

from casebridge import intakes, partners, pathways
from tests.conftest import ACTOR, make_person


def _intake(store, name, received_on):
    person = make_person(store, name=name)
    return intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Help",
        received_on=received_on,
    )


def test_past_day_pathways_report_keeps_that_day(clinic):
    store = clinic["store"]
    partner = partners.add_partner(
        store,
        ACTOR,
        organisation="Housing Advice Co",
        issue_areas="housing",
        response_target_days=7,
    )
    pathway = pathways.create_pathway(
        store,
        ACTOR,
        name="Housing route",
        issue_area="housing",
        owner_staff_id=clinic["supervisor"]["id"],
        target_days=30,
        review_on="2026-12-01",
    )
    pathways.add_step(store, ACTOR, pathway_id=pathway["id"], title="Triage", step_kind="triage")
    pathways.add_step(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        title="Refer",
        step_kind="refer",
        partner_id=partner["id"],
        handoff_method="secure email",
    )
    pathways.add_step(store, ACTOR, pathway_id=pathway["id"], title="Check", step_kind="follow_up")
    pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="active", on="2026-03-01")
    first = _intake(store, "Sam Lee", "2026-03-02")
    use = pathways.start_use(
        store, ACTOR, pathway_id=pathway["id"], intake_id=first["id"], started_on="2026-03-02"
    )

    before = pathways.pathway_report(store, as_of="2026-03-31")
    assert before["totals"]["uses"] == 1
    assert before["totals"]["completed"] == 0
    assert before["totals"]["in_progress"] == 1
    assert before["totals"]["deviations"] == 0
    assert before["mean_completion_days"] is None

    pathways.advance_use(
        store,
        ACTOR,
        use["id"],
        to_position=3,
        to_status="completed",
        on="2026-04-11",
        outcome="done",
        deviation_reason="skipped queue",
    )
    second = _intake(store, "Jo Ray", "2026-04-20")
    pathways.start_use(
        store, ACTOR, pathway_id=pathway["id"], intake_id=second["id"], started_on="2026-04-20"
    )

    march = pathways.pathway_report(store, as_of="2026-03-31")
    assert march["totals"] == before["totals"]
    assert march["mean_completion_days"] is None
    assert march["by_pathway"] == before["by_pathway"]
    assert march["stale_in_progress"] == []

    april = pathways.pathway_report(store, as_of="2026-04-30")
    assert april["totals"]["uses"] == 2
    assert april["totals"]["completed"] == 1
    assert april["totals"]["in_progress"] == 1
    assert april["totals"]["deviations"] == 1
    assert april["mean_completion_days"] == 40.0
    row = april["by_pathway"][0]
    assert row["uses"] == 2
    assert row["completed"] == 1
    assert row["in_progress"] == 1
    assert row["abandoned"] == 0
    assert row["deviations"] == 1
    assert row["mean_days"] == 40.0
    assert row["within_target_pct"] == 0.0
