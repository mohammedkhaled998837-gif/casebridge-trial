"""Future-dated annual report steps must not count today.

Hand calculation: a 2026 report with all required sections ready and
14 collected figures. Verifying, approving or publishing with a date
17 days ahead must record nothing: the figure stays unverified, the
report stays in_review with no approved_on, then unpublished. The
same steps today record once: 14/14 figures verified, approved and
published today. A future publication target stays a legitimate plan.
"""

from datetime import date, timedelta

import pytest

from casebridge import annual_pack, annual_report, governance
from casebridge.errors import CasebridgeError
from tests.conftest import ACTOR

BODY = "This section describes the year in enough detail. " * 3


def test_future_verify_approve_publish_refused_by_name(clinic):
    store = clinic["store"]
    future = (date.today() + timedelta(days=17)).isoformat()
    report = annual_report.create_report(
        store,
        ACTOR,
        year=2026,
        summary="A year of access work.",
        prepared_by_staff_id=clinic["attorney"]["id"],
        publication_target_on=future,
    )
    assert report["publication_target_on"] == future
    for kind in annual_report.REQUIRED_SECTIONS:
        section = annual_report.upsert_section(
            store, ACTOR, report_id=report["id"], kind=kind, title=kind, body=BODY
        )
        annual_report.transition_section(
            store, ACTOR, section["id"], to_status="ready", min_section_chars=100
        )
    annual_pack.collect_figures(store, ACTOR, report["id"])
    figures = annual_report.list_figures(store, report_id=report["id"])
    assert len(figures) == 14
    with pytest.raises(CasebridgeError, match="on cannot be in the future"):
        annual_report.verify_figure(
            store,
            ACTOR,
            figures[0]["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on=future,
        )
    after = annual_report.list_figures(store, report_id=report["id"])
    assert sum(1 for f in after if f["verified_on"]) == 0
    for figure in figures:
        annual_report.verify_figure(
            store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
        )
    member = governance.add_board_member(
        store, ACTOR, full_name="Bea Trustee", appointed_on="2025-01-01", role="chair"
    )
    annual_report.transition_report(store, ACTOR, report["id"], to_status="in_review")
    with pytest.raises(CasebridgeError, match="on cannot be in the future"):
        annual_report.transition_report(
            store,
            ACTOR,
            report["id"],
            to_status="approved",
            approved_by_board_member_id=member["id"],
            on=future,
        )
    current = annual_report.list_reports(store)[0]
    assert current["status"] == "in_review"
    assert current["approved_on"] is None
    approved = annual_report.transition_report(
        store, ACTOR, report["id"], to_status="approved", approved_by_board_member_id=member["id"]
    )
    assert approved["approved_on"] == date.today().isoformat()
    with pytest.raises(CasebridgeError, match="on cannot be in the future"):
        annual_report.transition_report(
            store, ACTOR, report["id"], to_status="published", on=future
        )
    current = annual_report.list_reports(store)[0]
    assert current["status"] == "approved"
    assert current["published_on"] is None
    published = annual_report.transition_report(store, ACTOR, report["id"], to_status="published")
    assert published["published_on"] == date.today().isoformat()
    assert published["readiness"]["figures_verified"] == 14
