"""Future-dated funder pack steps must not land in today's report.

Hand calculation: a Q1 pack (period 2026-01-01..2026-03-31, due in
30 days, a legitimate future plan) is ready to submit. Dating the
figure verification, the submission, a funder query, its response,
or the acceptance 17 days ahead must refuse by field name and record
nothing: the pack stays in_review with submission_count 0 and no
submitted/accepted date, and no query exists. The same steps today
record once: submission_count 1, submitted and accepted today, one
responded query, and the report shows accepted = 1.
"""

from datetime import date, timedelta

import pytest

from casebridge import funder_figures, funder_packs, funding
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_funder_pack_steps_refused_by_name(clinic):
    store = clinic["store"]
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        reference="CF-2026-1",
        amount_cents=1_000_000,
        currency="EGP",
        starts_on="2026-01-01",
        ends_on="2027-12-31",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    pack = funder_packs.create_pack(
        store,
        ACTOR,
        grant_id=grant["id"],
        title="Q1 report",
        period_start="2026-01-01",
        period_end="2026-03-31",
        due_on=(today + timedelta(days=30)).isoformat(),
        prepared_by_staff_id=clinic["attorney"]["id"],
    )
    for req in funder_packs.list_requirements(store, pack_id=pack["id"]):
        funder_packs.transition_requirement(
            store, ACTOR, req["id"], to_status="ready", evidence_ref=f"docs/{req['kind']}.pdf"
        )
    funder_figures.collect_figures(store, ACTOR, pack["id"])
    figure = funder_figures.list_figures(store, pack_id=pack["id"])[0]

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        funder_figures.verify_figure(
            store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"], on=future
        )
    assert funder_figures.list_figures(store, pack_id=pack["id"])[0]["verified_on"] is None

    funder_figures.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="in_review")

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        funder_packs.transition_pack(
            store, ACTOR, pack["id"], to_status="submitted", on=future, submitted_ref="CF-Q1"
        )
    with pytest.raises(ValidationError, match="raised_on cannot be in the future"):
        funder_figures.add_query(
            store, ACTOR, pack_id=pack["id"], question="Why?", raised_on=future
        )
    detail = funder_packs.pack_detail(store, pack["id"])
    assert detail["status"] == "in_review"
    assert detail["submission_count"] == 0
    assert detail["submitted_on"] is None
    assert funder_figures.list_queries(store, pack_id=pack["id"]) == []

    submitted = funder_packs.transition_pack(
        store, ACTOR, pack["id"], to_status="submitted", submitted_ref="CF-Q1"
    )
    assert submitted["submission_count"] == 1
    assert submitted["submitted_on"] == today.isoformat()

    query = funder_figures.add_query(store, ACTOR, pack_id=pack["id"], question="Why?")
    with pytest.raises(ValidationError, match="on cannot be in the future"):
        funder_figures.transition_query(
            store, ACTOR, query["id"], to_status="responded", response="ok", on=future
        )
    assert funder_figures.list_queries(store, pack_id=pack["id"])[0]["status"] == "open"
    funder_figures.transition_query(store, ACTOR, query["id"], to_status="responded", response="ok")

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="accepted", on=future)
    assert funder_packs.pack_detail(store, pack["id"])["status"] == "submitted"

    accepted = funder_packs.transition_pack(store, ACTOR, pack["id"], to_status="accepted")
    assert accepted["accepted_on"] == today.isoformat()
    report = funder_packs.funder_pack_report(store)
    assert report["by_status"]["accepted"] == 1
    assert report["open_queries"] == []
