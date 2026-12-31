"""Combined coordinator attention report."""

from conftest import CHOICES

from casebridge import (
    attention,
    dse,
    feedback,
    funding,
    matters,
    retention,
    supervision,
    volunteers,
)
from tests.conftest import ACTOR, make_matter


def test_attention_report_aggregates(clinic):
    store = clinic["store"]
    # Active volunteer with training expiring soon and no supervision.
    vol = volunteers.add_volunteer(store, ACTOR, full_name="Vera Vol", applied_on="2026-01-02")
    for kind in ("induction", "safeguarding", "confidentiality"):
        volunteers.record_training(
            store,
            ACTOR,
            vol["id"],
            kind=kind,
            course=kind,
            completed_on="2026-01-10",
            valid_months=2,
        )
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="screening", on="2026-01-11")
    volunteers.transition_volunteer(store, ACTOR, vol["id"], to_status="training", on="2026-01-11")
    volunteers.transition_volunteer(
        store,
        ACTOR,
        vol["id"],
        to_status="active",
        on="2026-01-12",
        supervisor_id=clinic["supervisor"]["id"],
    )
    # Grant with overdue reporting.
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    grant = funding.add_grant(
        store,
        ACTOR,
        programme_id=programme["id"],
        funder="City Foundation",
        amount_cents=100_000,
        currency="EGP",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        reporting_due_on="2026-02-01",
    )
    funding.transition_grant(store, ACTOR, grant["id"], to_status="awarded")
    funding.transition_grant(store, ACTOR, grant["id"], to_status="active")
    # Retention item due.
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-01-15",
        reason="done",
        force_reason="settled",
        outcome_code="advice_only",
    )
    retention.set_policy(store, ACTOR, record_type="matter", retain_months=1, action="destroy")
    retention.generate_schedule(store, ACTOR)
    # Survey closing soon below target.
    survey = feedback.create_survey(
        store,
        ACTOR,
        title="Spring",
        opens_on="2026-02-01",
        closes_on="2026-03-10",
        response_target=50,
    )
    feedback.transition_survey(store, ACTOR, survey["id"], to_status="open", on="2026-02-01")

    report = attention.attention_report(store, as_of="2026-03-01", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert areas == {
        "volunteers",
        "funding",
        "retention",
        "feedback",
        "records",
        "supervision",
        "dse",
    }
    assert report["items"][0]["severity"] == "high"
    assert "reporting overdue" in report["items"][0]["message"]
    assert report["counts"]["high"] >= 1
    messages = " | ".join(i["message"] for i in report["items"])
    assert "no supervision" in messages
    assert "due for destroy" in messages
    assert "closes 2026-03-10" in messages


def test_attention_report_quiet_when_nothing_due(clinic):
    # The clinic attorney needs a supervision arrangement to be quiet.
    supervision.create_arrangement(
        clinic["store"],
        ACTOR,
        supervisee_staff_id=clinic["attorney"]["id"],
        supervisor_staff_id=clinic["supervisor"]["id"],
        cadence_days=90,
        starts_on="2026-02-01",
    )
    # Both staff need a DSE assessment to be quiet.
    dse.add_assessment(
        clinic["store"],
        ACTOR,
        staff_id=clinic["attorney"]["id"],
        assessed_by_staff_id=clinic["supervisor"]["id"],
        assessed_on="2026-02-01",
        review_interval_days=365,
    )
    dse.add_assessment(
        clinic["store"],
        ACTOR,
        staff_id=clinic["supervisor"]["id"],
        assessed_by_staff_id=clinic["attorney"]["id"],
        assessed_on="2026-02-01",
        review_interval_days=365,
    )
    report = attention.attention_report(clinic["store"], as_of="2026-03-01", choices=CHOICES)
    assert report["items"] == []
    assert report["counts"] == {"high": 0, "medium": 0, "low": 0}


def test_attention_caseload_credentials_items(clinic):
    from casebridge import impact, interpreter_qa, partners, partnerships

    store = clinic["store"]
    make_matter(clinic, name="One Person")
    make_matter(clinic, name="Two Person")
    store.conn.execute("UPDATE staff SET capacity = 1 WHERE id = ?", (clinic["attorney"]["id"],))
    store.conn.commit()
    impact.add_outcome(store, ACTOR, title="Access", level="short")
    interpreter_qa.log_feedback(
        store,
        ACTOR,
        interpreter_id=clinic["interpreter"]["id"],
        severity="high",
        received_on="2026-02-15",
    )
    partner = partners.add_partner(
        store, ACTOR, organisation="Alliance", issue_areas="housing", response_target_days=7
    )
    mou = partnerships.create_mou(
        store,
        ACTOR,
        partner_id=partner["id"],
        title="MOU",
        starts_on="2026-01-01",
        ends_on="2026-04-01",
        review_on="2026-02-01",
    )
    partnerships.add_protocol(store, ACTOR, mou_id=mou["id"], title="Referrals")
    partnerships.transition_mou(store, ACTOR, mou["id"], "signed", on="2026-01-15")
    partnerships.transition_mou(store, ACTOR, mou["id"], "active", on="2026-01-16")
    report = attention.attention_report(store, as_of="2026-03-01", choices=CHOICES)
    areas = {item["area"] for item in report["items"]}
    assert {"wellbeing", "impact", "interpreter_qa", "partnerships"} <= areas


def test_attention_builders_declared_in_order():
    from casebridge.attention_registry import ATTENTION_BUILDERS

    names = [getattr(builder, "__name__", "equipment") for builder in ATTENTION_BUILDERS]
    assert names[:15] == [
        "education_attention",
        "complaints_attention",
        "policies_attention",
        "assets_attention",
        "finance_ops_attention",
        "rota_safety_attention",
        "rooms_travel_attention",
        "training_attention",
        "interpreters_transport_attention",
        "translation_archive_attention",
        "visitors_utilities_attention",
        "fire_cleaning_attention",
        "pat_reminders_attention",
        "asbestos_coshh_attention",
        "air_continuity_attention",
    ]
    assert len(names) > 15
