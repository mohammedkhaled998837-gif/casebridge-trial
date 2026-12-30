"""Future-dated pathway movements are refused by field name.

Hand calculation: three steps expect 2 + 5 + 14 = 21 days against a
30-day target. A use started 10 days ago and completed today took
10 days, so the report mean is 10.0 and within-target is 100.0%.
The same movements dated 17 days ahead must record nothing: the
pathway stays draft with no review date taken, and no use exists.
"""

from datetime import date, timedelta

import pytest

from casebridge import intakes, partners, pathways
from casebridge.errors import ValidationError
from tests.conftest import ACTOR, make_person

TODAY = date.today()
FUTURE = (TODAY + timedelta(days=17)).isoformat()


def make_pathway(clinic):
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
        review_on=(TODAY + timedelta(days=90)).isoformat(),
    )
    pathways.add_step(
        store, ACTOR, pathway_id=pathway["id"], title="Triage", step_kind="triage", expected_days=2
    )
    pathways.add_step(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        title="Refer",
        step_kind="refer",
        partner_id=partner["id"],
        expected_days=5,
        handoff_method="secure email",
        required_documents="tenancy",
    )
    pathways.add_step(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        title="Check",
        step_kind="follow_up",
        expected_days=14,
    )
    return pathway


def test_future_pathway_movements_refused_by_name(clinic):
    store = clinic["store"]
    pathway = make_pathway(clinic)

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        pathways.transition_pathway(store, ACTOR, pathway["id"], to_status="active", on=FUTURE)
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        pathways.review_pathway(
            store,
            ACTOR,
            pathway["id"],
            review_on=(TODAY + timedelta(days=120)).isoformat(),
            on=FUTURE,
        )
    row = pathways.list_pathways(store)[0]
    assert row["status"] == "draft"
    assert row["last_reviewed_on"] is None
    assert row["use_count"] == 0

    pathways.transition_pathway(
        store, ACTOR, pathway["id"], to_status="active", on=TODAY.isoformat()
    )
    person = make_person(store)
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="housing",
        summary="Help",
        received_on=(TODAY - timedelta(days=12)).isoformat(),
    )
    with pytest.raises(ValidationError, match="started_on cannot be in the future"):
        pathways.start_use(
            store, ACTOR, pathway_id=pathway["id"], intake_id=intake["id"], started_on=FUTURE
        )
    assert pathways.list_uses(store) == []

    use = pathways.start_use(
        store,
        ACTOR,
        pathway_id=pathway["id"],
        intake_id=intake["id"],
        started_on=(TODAY - timedelta(days=10)).isoformat(),
    )
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        pathways.advance_use(
            store,
            ACTOR,
            use["id"],
            to_position=3,
            to_status="completed",
            on=FUTURE,
            outcome="housed",
            deviation_reason="direct",
        )
    assert pathways.list_uses(store)[0]["status"] == "in_progress"

    done = pathways.advance_use(
        store,
        ACTOR,
        use["id"],
        to_position=3,
        to_status="completed",
        on=TODAY.isoformat(),
        outcome="housed",
        deviation_reason="direct",
    )
    assert done["completed_on"] == TODAY.isoformat()
    report = pathways.pathway_report(store, as_of=TODAY.isoformat())
    assert report["totals"]["completed"] == 1
    assert report["mean_completion_days"] == 10.0
    assert report["by_pathway"][0]["within_target_pct"] == 100.0
