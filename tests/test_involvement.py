import pytest

from casebridge import involvement, involvement_actions
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, CHOICES, make_person


def _panel_with_members(clinic, names=("Jo", "Kim", "Pat", "Rue")):
    store = clinic["store"]
    panel = involvement.create_panel(
        store,
        ACTOR,
        name="Housing voices",
        focus="housing",
        facilitator_staff_id=clinic["supervisor"]["id"],
        starts_on="2026-01-01",
    )
    members = []
    for name in names:
        member = involvement.add_member(
            store, ACTOR, panel_id=panel["id"], display_name=name, consent_to_contact=True
        )
        members.append(
            involvement.transition_member(
                store, ACTOR, member["id"], to_status="active", on="2026-01-02"
            )
        )
    return panel, members


def test_panel_activation_needs_members_and_unique_name(clinic):
    store = clinic["store"]
    panel = involvement.create_panel(store, ACTOR, name="Voices")
    with pytest.raises(RuleError, match="active members"):
        involvement.transition_panel(store, ACTOR, panel["id"], to_status="active")
    with pytest.raises(RuleError, match="already exists"):
        involvement.create_panel(store, ACTOR, name=" voices ")


def test_member_consent_chair_and_duplicates(clinic):
    store = clinic["store"]
    panel, members = _panel_with_members(clinic)
    person = make_person(store, name="Sam Lee")
    member = involvement.add_member(store, ACTOR, panel_id=panel["id"], person_id=person["id"])
    assert member["display_name"] == "Sam Lee"
    with pytest.raises(RuleError, match="consent"):
        involvement.transition_member(store, ACTOR, member["id"], to_status="active")
    involvement.transition_member(
        store, ACTOR, member["id"], to_status="active", consent_to_contact=True
    )
    with pytest.raises(RuleError, match="already on panel"):
        involvement.add_member(store, ACTOR, panel_id=panel["id"], person_id=person["id"])
    involvement.add_member(
        store, ACTOR, panel_id=panel["id"], display_name="Chair One", role="chair"
    )
    with pytest.raises(RuleError, match="already has a chair"):
        involvement.add_member(
            store, ACTOR, panel_id=panel["id"], display_name="Chair Two", role="chair"
        )
    assert members[0]["joined_on"] == "2026-01-02"


def test_meeting_quorum_and_attendance(clinic):
    store = clinic["store"]
    panel, members = _panel_with_members(clinic)
    involvement.transition_panel(store, ACTOR, panel["id"], to_status="active")
    meeting = involvement.schedule_meeting(
        store, ACTOR, panel_id=panel["id"], scheduled_on="2026-02-01", agenda="Access"
    )
    with pytest.raises(RuleError, match="already meets"):
        involvement.schedule_meeting(store, ACTOR, panel_id=panel["id"], scheduled_on="2026-02-01")
    involvement.record_attendance(
        store, ACTOR, meeting_id=meeting["id"], member_id=members[0]["id"]
    )
    with pytest.raises(RuleError, match="not quorate"):
        involvement.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    involvement.record_attendance(
        store, ACTOR, meeting_id=meeting["id"], member_id=members[1]["id"]
    )
    involvement.record_attendance(
        store,
        ACTOR,
        meeting_id=meeting["id"],
        member_id=members[2]["id"],
        attended=False,
        apologies=True,
    )
    held = involvement.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    assert held["quorate"] is True and held["attended_count"] == 2
    with pytest.raises(StateError):
        involvement.transition_meeting(store, ACTOR, meeting["id"], to_status="cancelled")


def test_recommendation_lifecycle_and_report(clinic):
    store = clinic["store"]
    panel, members = _panel_with_members(clinic)
    involvement.transition_panel(store, ACTOR, panel["id"], to_status="active")
    meeting = involvement.schedule_meeting(
        store, ACTOR, panel_id=panel["id"], scheduled_on="2026-02-01"
    )
    for member in members[:2]:
        involvement.record_attendance(
            store, ACTOR, meeting_id=meeting["id"], member_id=member["id"]
        )
    involvement.transition_meeting(store, ACTOR, meeting["id"], to_status="held")
    rec = involvement_actions.add_recommendation(
        store,
        ACTOR,
        panel_id=panel["id"],
        meeting_id=meeting["id"],
        title="Evening sessions",
        category="accessibility",
        proposed_on="2026-02-01",
    )
    with pytest.raises(RuleError, match="owner"):
        involvement_actions.transition_recommendation(
            store, ACTOR, rec["id"], to_status="accepted", due_on="2026-03-01"
        )
    with pytest.raises(RuleError, match="unanswered"):
        involvement.transition_panel(store, ACTOR, panel["id"], to_status="closed")
    involvement_actions.transition_recommendation(
        store,
        ACTOR,
        rec["id"],
        to_status="accepted",
        owner_staff_id=clinic["supervisor"]["id"],
        due_on="2026-03-01",
        on="2026-02-05",
    )
    with pytest.raises(RuleError, match="written response"):
        involvement_actions.transition_recommendation(
            store, ACTOR, rec["id"], to_status="implemented"
        )
    report = involvement_actions.involvement_report(
        store, as_of="2026-03-15", unanswered_target_days=30
    )
    assert report["totals"]["overdue_recommendations"] == 1
    assert report["panels"][0]["attendance_rate_pct"] == 100.0
    done = involvement_actions.transition_recommendation(
        store,
        ACTOR,
        rec["id"],
        to_status="implemented",
        response="Evening session added",
        on="2026-03-20",
    )
    assert done["implemented_on"] == "2026-03-20"


def test_expenses_receipt_threshold_and_payment(clinic):
    store = clinic["store"]
    panel, members = _panel_with_members(clinic)
    with pytest.raises(ValidationError, match="receipt"):
        involvement_actions.claim_expense(
            store,
            ACTOR,
            member_id=members[0]["id"],
            amount_cents=5000,
            kind="childcare",
            choices=CHOICES,
        )
    claim = involvement_actions.claim_expense(
        store,
        ACTOR,
        member_id=members[0]["id"],
        amount_cents=5000,
        kind="childcare",
        receipt_ref="R-1",
        claimed_on="2026-02-02",
        choices=CHOICES,
    )
    with pytest.raises(StateError):
        involvement_actions.transition_expense(store, ACTOR, claim["id"], to_status="paid")
    involvement_actions.transition_expense(
        store, ACTOR, claim["id"], to_status="approved", on="2026-02-03"
    )
    paid = involvement_actions.transition_expense(
        store, ACTOR, claim["id"], to_status="paid", on="2026-02-04"
    )
    assert paid["paid_on"] == "2026-02-04"
    for day, state in (("01", None), ("02", "submitted"), ("03", "approved"), ("04", "paid")):
        report = involvement_actions.involvement_report(
            store, as_of=f"2026-02-{day}", unanswered_target_days=30
        )
        expenses = report["panels"][0]["expenses_by_status"]
        assert expenses == ({state: {"count": 1, "total_cents": 5000}} if state else {})
    assert panel["status"] == "forming"


def test_unanswered_target_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    panel, _members = _panel_with_members(clinic)
    involvement_actions.add_recommendation(
        store, ACTOR, panel_id=panel["id"], title="Evening sessions", proposed_on="2026-01-01"
    )
    # Hand age: 2026-01-01 -> 2026-02-15 is 45 days.
    report = involvement_actions.involvement_report(
        store, as_of="2026-02-15", unanswered_target_days=10
    )
    assert report["unanswered_target_days"] == 10
    assert report["totals"]["unanswered_recommendations"] == 1
    for target in (45, 60):
        report = involvement_actions.involvement_report(
            store, as_of="2026-02-15", unanswered_target_days=target
        )
        assert report["totals"]["unanswered_recommendations"] == 0
    report = involvement_actions.involvement_report(
        store, as_of="2026-02-15", unanswered_target_days=None
    )
    assert report["unanswered_target_days"] is None
    assert report["totals"]["unanswered_recommendations"] is None
    with pytest.raises(TypeError, match="unanswered_target_days"):
        involvement_actions.involvement_report(store, as_of="2026-02-15")  # type: ignore[call-arg]
    for bad in (0 - 1, True, "10"):
        with pytest.raises(ValidationError, match="unanswered_target_days"):
            involvement_actions.involvement_report(
                store,
                as_of="2026-02-15",
                unanswered_target_days=bad,  # type: ignore[arg-type]
            )
    assert not hasattr(involvement, "UNANSWERED_DAYS")
