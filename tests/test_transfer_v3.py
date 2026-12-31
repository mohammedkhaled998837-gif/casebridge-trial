from conftest import ACTOR, make_matter, make_person

from casebridge import checklists, partners, scheduling, sessions, transfer
from casebridge.store import Store


def test_export_import_round_trip_includes_v3(clinic, tmp_path):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    template = checklists.create_template(
        store,
        ACTOR,
        name="Housing standard",
        issue_area="housing",
        items=["Tenancy deposit records"],
    )
    checklists.apply_template(store, ACTOR, template["id"], matter_id=matter["id"])
    partner = partners.add_partner(
        store, ACTOR, organisation="Housing Alliance", issue_areas="housing", response_target_days=7
    )
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="",
        reason="x",
        sent_on="2026-01-10",
        matter_id=matter["id"],
        partner_id=partner["id"],
    )
    partners.add_followup(store, ACTOR, referral["id"], due_on="2026-01-17")
    session = sessions.create_session(
        store,
        ACTOR,
        title="Housing clinic",
        starts_at="2026-02-02T09:00:00+00:00",
        ends_at="2026-02-02T12:00:00+00:00",
        capacity=5,
        max_session_hours=8,
        issue_area="housing",
        lead_staff_id=clinic["attorney"]["id"],
    )
    guest = make_person(store, name="Session Guest")
    sessions.book_session(
        store, ACTOR, session["id"], person_id=guest["id"], booked_on="2026-01-20"
    )
    bundle = transfer.export_bundle(store)
    assert bundle["schema_version"] == 51
    restored = Store(tmp_path / "restored.db")
    try:
        result = transfer.import_bundle(restored, ACTOR, bundle)
        assert result["counts"]["clinic_sessions"] == 1
        assert result["counts"]["session_bookings"] == 1
        assert result["counts"]["partners"] == 1
        assert result["counts"]["referral_followups"] == 1
        assert result["counts"]["checklist_templates"] == 1
        detail = sessions.get_session(restored, session["id"])
        assert detail["booked_count"] == 1
    finally:
        restored.close()


def test_v2_bundle_imports_with_v3_defaults(clinic, tmp_path):
    store = clinic["store"]
    make_matter(clinic)
    bundle = transfer.export_bundle(store)
    bundle["schema_version"] = 2
    for table in (
        "checklist_templates",
        "checklist_template_items",
        "partners",
        "referral_followups",
        "clinic_sessions",
        "session_staff",
        "session_interpreters",
        "session_bookings",
    ):
        del bundle["tables"][table]
    for row in bundle["tables"]["matters"]:
        del row["outcome_code"]
        del row["outcome_recorded_on"]
    for row in bundle["tables"]["documents"]:
        del row["template_item_id"]
    restored = Store(tmp_path / "v2.db")
    try:
        result = transfer.import_bundle(restored, ACTOR, bundle)
        assert result["counts"]["clinic_sessions"] == 0
        assert result["counts"]["matters"] == 1
    finally:
        restored.close()
