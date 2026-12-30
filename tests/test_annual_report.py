import pytest

from casebridge import annual_pack, annual_report, governance, matters
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR, make_matter

BODY = "This section describes the year in enough detail for readers. " * 3


def _report(clinic):
    return annual_report.create_report(
        clinic["store"],
        ACTOR,
        year=2026,
        summary="A year of access work.",
        prepared_by_staff_id=clinic["attorney"]["id"],
        publication_target_on="2027-03-31",
    )


def _ready_report(clinic):
    store = clinic["store"]
    report = _report(clinic)
    for kind in annual_report.REQUIRED_SECTIONS:
        section = annual_report.upsert_section(
            store,
            ACTOR,
            report_id=report["id"],
            kind=kind,
            title=kind.replace("_", " ").title(),
            body=BODY,
        )
        annual_report.transition_section(
            store, ACTOR, section["id"], to_status="ready", min_section_chars=100
        )
    annual_pack.collect_figures(store, ACTOR, report["id"])
    for figure in annual_report.list_figures(store, report_id=report["id"]):
        annual_report.verify_figure(
            store,
            ACTOR,
            figure["id"],
            verified_by_staff_id=clinic["supervisor"]["id"],
            on="2027-02-01",
        )
    return report


def test_create_report_defaults_and_duplicate_year(clinic):
    store = clinic["store"]
    report = _report(clinic)
    assert report["period_start"] == "2026-01-01"
    assert report["readiness"]["ready"] is False
    with pytest.raises(RuleError, match="already exists"):
        annual_report.create_report(store, ACTOR, year=2026)


def test_section_ready_needs_body_and_edit_resets(clinic):
    store = clinic["store"]
    report = _report(clinic)
    section = annual_report.upsert_section(
        store, ACTOR, report_id=report["id"], kind="chair", title="Chair", body="Short."
    )
    with pytest.raises(RuleError, match="characters"):
        annual_report.transition_section(
            store, ACTOR, section["id"], to_status="ready", min_section_chars=100
        )
    section = annual_report.upsert_section(
        store, ACTOR, report_id=report["id"], kind="chair", title="Chair", body=BODY
    )
    ready = annual_report.transition_section(
        store, ACTOR, section["id"], to_status="ready", min_section_chars=100
    )
    assert ready["status"] == "ready"
    edited = annual_report.upsert_section(
        store, ACTOR, report_id=report["id"], kind="chair", title="Chair", body=BODY + "More."
    )
    assert edited["status"] == "draft"


def test_collect_figures_counts_period_and_skips_verified(clinic):
    store = clinic["store"]
    make_matter(clinic)
    report = _report(clinic)
    collected = annual_pack.collect_figures(store, ACTOR, report["id"])
    figures = {f["key"]: f["value"] for f in collected["collected"]}
    assert figures["intakes_received"] == 1
    assert figures["matters_opened"] == 1
    figure = next(
        f
        for f in annual_report.list_figures(store, report_id=report["id"])
        if f["key"] == "matters_opened"
    )
    with pytest.raises(RuleError, match="cannot verify"):
        annual_report.verify_figure(
            store, ACTOR, figure["id"], verified_by_staff_id=clinic["attorney"]["id"]
        )
    annual_report.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    make_matter(clinic, name="Second Person")
    again = annual_pack.collect_figures(store, ACTOR, report["id"])
    assert "matters_opened" in again["skipped_verified"]
    figures = {
        f["key"]: f["value"] for f in annual_report.list_figures(store, report_id=report["id"])
    }
    assert figures["matters_opened"] == 1  # verified value frozen
    assert figures["intakes_received"] == 2  # unverified refreshed


def test_approval_publication_gates_and_freeze(clinic, tmp_path):
    store = clinic["store"]
    report = _ready_report(clinic)
    member = governance.add_board_member(
        store, ACTOR, full_name="Bea Trustee", appointed_on="2025-01-01", role="chair"
    )
    with pytest.raises(StateError):
        annual_report.transition_report(
            store,
            ACTOR,
            report["id"],
            to_status="approved",
            approved_by_board_member_id=member["id"],
        )
    annual_report.transition_report(store, ACTOR, report["id"], to_status="in_review")
    approved = annual_report.transition_report(
        store,
        ACTOR,
        report["id"],
        to_status="approved",
        approved_by_board_member_id=member["id"],
        on="2027-02-15",
    )
    assert approved["readiness"]["ready"] is True
    with pytest.raises(StateError, match="frozen"):
        annual_report.upsert_section(
            store, ACTOR, report_id=report["id"], kind="ceo", title="CEO", body=BODY
        )
    with pytest.raises(RuleError, match="before approval"):
        annual_report.transition_report(
            store, ACTOR, report["id"], to_status="published", on="2027-02-01"
        )
    published = annual_report.transition_report(
        store, ACTOR, report["id"], to_status="published", on="2027-03-01"
    )
    assert published["published_on"] == "2027-03-01"
    pack = annual_pack.data_pack(store, report["id"])
    assert pack["report"]["status"] == "published"
    markdown = annual_pack.render_markdown(pack)
    assert "Key figures" in markdown and "Matters opened" in markdown
    written = annual_pack.write_pack(store, report["id"], tmp_path / "pack.md")
    assert written["bytes"] > 0
    overview = annual_pack.annual_overview(store, as_of="2027-04-01")
    assert overview["unpublished"] == 0


def test_figure_update_clears_verification(clinic):
    store = clinic["store"]
    report = _report(clinic)
    figure = annual_report.add_figure(
        store,
        ACTOR,
        report_id=report["id"],
        key="income_cents",
        label="Income (cents)",
        value=1000,
        source="finance",
    )
    annual_report.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    updated = annual_report.update_figure(store, ACTOR, figure["id"], value=1100)
    assert updated["verified_on"] is None


def test_figure_rows_parser_refuses_malformed():
    assert annual_pack._figure_rows("a: A: SELECT 1\n  WHERE x = ?") == (
        ("a", "A", "SELECT 1 WHERE x = ?"),
    )
    for bad in (
        "a: A: SELECT 1; SELECT 2",
        "a: A: SELECT 1\na: B: SELECT 2",
        "a A SELECT 1",
        "1a: A: SELECT 1",
        "a: : SELECT 1",
        "a: A: DELETE FROM t",
        "",
    ):
        with pytest.raises(ValueError, match="figure"):
            annual_pack._figure_rows(bad)


def test_section_ready_minimum_is_clinic_choice(clinic):
    store = clinic["store"]
    report = _report(clinic)
    body = "x" * 42
    section = annual_report.upsert_section(
        store, ACTOR, report_id=report["id"], kind="chair", title="Chair", body=body
    )
    with pytest.raises(RuleError, match="min_section_chars"):
        annual_report.transition_section(store, ACTOR, section["id"], to_status="ready")
    with pytest.raises(RuleError, match="42.*43|min_section_chars"):
        annual_report.transition_section(
            store, ACTOR, section["id"], to_status="ready", min_section_chars=43
        )
    for bad in (0, -1, True, "40"):
        with pytest.raises(Exception, match="min_section_chars"):
            annual_report.transition_section(
                store, ACTOR, section["id"], to_status="ready", min_section_chars=bad
            )
    ready = annual_report.transition_section(
        store, ACTOR, section["id"], to_status="ready", min_section_chars=40
    )
    assert ready["status"] == "ready"
    assert ready["min_section_chars"] == 40
    draft = annual_report.transition_section(store, ACTOR, section["id"], to_status="draft")
    assert draft["status"] == "draft"


def _ready_report_with_closed_matter(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-02-01",
        reason="Advice given",
        force_reason="Documents not needed for advice-only matter",
        outcome_code="advice_only",
    )
    return _ready_report(clinic), matter


def _approved_report_with_closed_matter(clinic):
    store = clinic["store"]
    report, matter = _ready_report_with_closed_matter(clinic)
    member = governance.add_board_member(
        store, ACTOR, full_name="Bea Trustee", appointed_on="2025-01-01", role="chair"
    )
    annual_report.transition_report(store, ACTOR, report["id"], to_status="in_review")
    annual_report.transition_report(
        store,
        ACTOR,
        report["id"],
        to_status="approved",
        approved_by_board_member_id=member["id"],
        on="2027-02-15",
    )
    return report, matter


def test_approved_pack_keeps_saved_outcome_breakdown_after_reopen(clinic, tmp_path):
    store = clinic["store"]
    report, matter = _approved_report_with_closed_matter(clinic)
    matters.reopen_matter(store, ACTOR, matter["id"], reason="Closed in error")
    pack = annual_pack.data_pack(store, report["id"])
    figures = {f["key"]: f["value"] for f in pack["figures"]}
    assert figures["matters_closed"] == 1
    assert pack["matters_closed_by_outcome"] == {"advice_only": 1}
    written = annual_pack.write_pack(store, report["id"], tmp_path / "pack.md")
    assert written["bytes"] > 0
    assert "- advice_only: 1" in (tmp_path / "pack.md").read_text(encoding="utf-8")


def test_pack_export_refuses_breakdown_mismatch_until_reviewed(clinic, tmp_path):
    store = clinic["store"]
    report, matter = _approved_report_with_closed_matter(clinic)
    # A report approved before breakdowns were saved has no saved
    # outcome figures; reopening then leaves figure 1 against a live
    # breakdown of 0, which must not export as an approved pack.
    store.conn.execute(
        "DELETE FROM annual_report_figures WHERE report_id = ?"
        " AND key LIKE 'matters_closed_outcome_%'",
        (report["id"],),
    )
    matters.reopen_matter(store, ACTOR, matter["id"], reason="Closed in error")
    with pytest.raises(RuleError, match="review.*before export|before export.*review"):
        annual_pack.write_pack(store, report["id"], tmp_path / "pack.md")
    assert not (tmp_path / "pack.md").exists()
    cancelled = annual_report.transition_report(store, ACTOR, report["id"], to_status="in_review")
    assert cancelled["status"] == "in_review"
    assert cancelled["approved_on"] is None
    assert cancelled["approved_by_board_member_id"] is None
    figure = next(
        f
        for f in annual_report.list_figures(store, report_id=report["id"])
        if f["key"] == "matters_closed"
    )
    annual_report.update_figure(store, ACTOR, figure["id"], value=0)
    annual_report.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    member = governance.list_board_members(store)[0]
    annual_report.transition_report(
        store,
        ACTOR,
        report["id"],
        to_status="approved",
        approved_by_board_member_id=member["id"],
        on="2027-02-20",
    )
    pack = annual_pack.data_pack(store, report["id"])
    assert pack["matters_closed_by_outcome"] == {}


def test_approval_refuses_breakdown_that_does_not_add_up(clinic):
    store = clinic["store"]
    report, _matter = _ready_report_with_closed_matter(clinic)
    figure = next(
        f
        for f in annual_report.list_figures(store, report_id=report["id"])
        if f["key"] == "matters_closed"
    )
    annual_report.update_figure(store, ACTOR, figure["id"], value=2)
    annual_report.verify_figure(
        store, ACTOR, figure["id"], verified_by_staff_id=clinic["supervisor"]["id"]
    )
    member = governance.add_board_member(
        store, ACTOR, full_name="Bea Trustee", appointed_on="2025-01-01", role="chair"
    )
    annual_report.transition_report(store, ACTOR, report["id"], to_status="in_review")
    with pytest.raises(RuleError, match="outcome breakdown total 1"):
        annual_report.transition_report(
            store,
            ACTOR,
            report["id"],
            to_status="approved",
            approved_by_board_member_id=member["id"],
            on="2027-02-15",
        )
