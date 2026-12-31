"""IT access: seats, admin grantors, reviews applying revocations."""

import pytest

from casebridge import intakes, it_access
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _system(clinic, **kw):
    kw.setdefault("name", "Case Manager Pro")
    kw.setdefault("category", "case_management")
    kw.setdefault("owner_staff_id", clinic["supervisor"]["id"])
    kw.setdefault("criticality", "critical")
    kw.setdefault("licence_seats", 2)
    kw.setdefault("licence_renewal_on", "2026-06-01")
    kw.setdefault("annual_cost_cents", 120_000)
    return it_access.add_system(clinic["store"], ACTOR, **kw)


def test_system_registration_guards(clinic):
    store = clinic["store"]
    with pytest.raises(ValidationError):
        it_access.add_system(store, ACTOR, name="Vault", criticality="critical")
    system = _system(clinic)
    with pytest.raises(RuleError):
        _system(clinic, name="case manager  pro")
    assert system["seats_free"] == 2
    assert system["review_overdue"]  # never reviewed
    listed = it_access.list_systems(
        store, status="active", as_of="2026-05-20", renewal_window_days=30
    )
    assert listed[0]["renewal_due"] and not listed[0]["renewal_overdue"]
    listed = it_access.list_systems(store, as_of="2026-06-05")
    assert listed[0]["renewal_overdue"]


def test_grant_seats_duplicates_and_admin_rules(clinic):
    store = clinic["store"]
    system = _system(clinic)
    paralegal = intakes.add_staff(
        store, ACTOR, name="Jo Fox", role="paralegal", languages="en", capacity=20
    )
    grant = it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
        granted_by_staff_id=clinic["supervisor"]["id"],
    )
    assert grant["access_level"] == "standard"
    with pytest.raises(RuleError):
        it_access.grant_access(
            store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"]
        )
    with pytest.raises(ValidationError):
        it_access.grant_access(
            store, ACTOR, system_id=system["id"], staff_id=paralegal["id"], access_level="admin"
        )
    with pytest.raises(RuleError):
        it_access.grant_access(
            store,
            ACTOR,
            system_id=system["id"],
            staff_id=paralegal["id"],
            access_level="admin",
            granted_by_staff_id=clinic["attorney"]["id"],
        )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=paralegal["id"],
        access_level="admin",
        granted_by_staff_id=clinic["supervisor"]["id"],
    )
    third = intakes.add_staff(
        store, ACTOR, name="Kim Ray", role="intake_worker", languages="en", capacity=20
    )
    with pytest.raises(RuleError):
        it_access.grant_access(store, ACTOR, system_id=system["id"], staff_id=third["id"])
    detail = it_access.list_systems(store)[0]
    assert detail["active_grants"] == 2 and detail["seats_free"] == 0
    assert detail["admin_grants"] == 1


def test_revoke_and_expiry(clinic):
    store = clinic["store"]
    system = _system(clinic, licence_seats=5)
    grant = it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
        expires_on="2026-02-10",
    )
    assert it_access.list_grants(store, as_of="2026-02-01")[0]["expiring_soon"]
    assert it_access.list_grants(store, as_of="2026-02-15")[0]["expiry_overdue"]
    result = it_access.expire_grants(store, ACTOR, as_of="2026-02-15")
    assert result["expired"] == 1
    assert it_access.expire_grants(store, ACTOR, as_of="2026-02-16")["expired"] == 0
    with pytest.raises(StateError):
        it_access.revoke_access(store, ACTOR, grant["id"], reason="Left", on="2026-02-16")
    again = it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-02-20",
    )
    revoked = it_access.revoke_access(
        store, ACTOR, again["id"], reason="Role changed", on="2026-03-01"
    )
    assert revoked["status"] == "revoked"
    assert len(it_access.list_grants(store, as_of="2026-02-01", status="active")) == 1
    assert not it_access.list_grants(store, as_of="2026-02-16", status="active")
    assert len(it_access.list_grants(store, as_of="2026-02-28", status="active")) == 1


def test_licence_renewal_rules(clinic):
    store = clinic["store"]
    system = _system(clinic)
    it_access.grant_access(store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"])
    it_access.grant_access(
        store, ACTOR, system_id=system["id"], staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(ValidationError):
        it_access.renew_licence(store, ACTOR, system["id"], licence_renewal_on="2026-06-01")
    with pytest.raises(RuleError):
        it_access.renew_licence(
            store, ACTOR, system["id"], licence_renewal_on="2027-06-01", licence_seats=1
        )
    renewed = it_access.renew_licence(
        store,
        ACTOR,
        system["id"],
        licence_renewal_on="2027-06-01",
        licence_seats=3,
        annual_cost_cents=135_000,
    )
    assert renewed["licence_seats"] == 3 and renewed["annual_cost_cents"] == 135_000


def test_access_review_applies_revocations(clinic):
    store = clinic["store"]
    system = _system(clinic, licence_seats=5)
    keep = it_access.grant_access(
        store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"]
    )
    drop = it_access.grant_access(
        store, ACTOR, system_id=system["id"], staff_id=clinic["supervisor"]["id"]
    )
    with pytest.raises(RuleError):
        it_access.create_review(
            store,
            ACTOR,
            system_id=system["id"],
            reviewer_staff_id=clinic["supervisor"]["id"],
            due_on="2026-02-01",
        )
    review = it_access.create_review(
        store,
        ACTOR,
        system_id=system["id"],
        reviewer_staff_id=clinic["attorney"]["id"],
        due_on="2026-02-01",
    )
    assert len(review["items"]) == 2 and review["pending_items"] == 2
    with pytest.raises(RuleError):
        it_access.create_review(
            store,
            ACTOR,
            system_id=system["id"],
            reviewer_staff_id=clinic["attorney"]["id"],
            due_on="2026-03-01",
        )
    with pytest.raises(RuleError):
        it_access.resolve_review(store, ACTOR, review["id"], to_status="completed")
    items = {item["grant_id"]: item for item in review["items"]}
    it_access.decide_review_item(
        store, ACTOR, items[keep["id"]]["id"], decision="keep", on="2026-01-20"
    )
    with pytest.raises(ValidationError):
        it_access.decide_review_item(
            store, ACTOR, items[drop["id"]]["id"], decision="revoke", on="2026-01-20"
        )
    it_access.decide_review_item(
        store,
        ACTOR,
        items[drop["id"]]["id"],
        decision="revoke",
        on="2026-01-20",
        note="Owner does not need day-to-day access",
    )
    done = it_access.resolve_review(
        store, ACTOR, review["id"], to_status="completed", on="2026-01-21"
    )
    assert done["status"] == "completed"
    grants = {g["id"]: g for g in it_access.list_grants(store)}
    assert grants[keep["id"]]["status"] == "active"
    assert grants[drop["id"]]["status"] == "revoked"
    assert grants[drop["id"]]["revoke_reason"] == "access review"
    detail = it_access.list_systems(store, as_of="2026-01-22")[0]
    assert detail["last_review_on"] == "2026-01-21" and not detail["review_overdue"]


def test_retirement_blocked_by_grants_and_reviews(clinic):
    store = clinic["store"]
    system = _system(clinic, licence_seats=5)
    grant = it_access.grant_access(
        store,
        ACTOR,
        system_id=system["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
    )
    with pytest.raises(RuleError):
        it_access.transition_system(store, ACTOR, system["id"], to_status="retired")
    it_access.revoke_access(store, ACTOR, grant["id"], reason="Migrating", on="2026-02-01")
    review = it_access.create_review(
        store,
        ACTOR,
        system_id=system["id"],
        reviewer_staff_id=clinic["attorney"]["id"],
        due_on="2026-02-10",
    )
    with pytest.raises(RuleError):
        it_access.transition_system(store, ACTOR, system["id"], to_status="retired")
    it_access.resolve_review(
        store, ACTOR, review["id"], to_status="cancelled", note="System retiring instead"
    )
    retired = it_access.transition_system(store, ACTOR, system["id"], to_status="retired")
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        it_access.grant_access(
            store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"]
        )


def test_inactive_staff_grants_flagged_in_report(clinic, desk_on):
    desk_on("2026-05-20")
    store = clinic["store"]
    system = _system(clinic, licence_seats=5)
    it_access.grant_access(store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"])
    intakes.deactivate_staff(store, ACTOR, clinic["attorney"]["id"])
    report = it_access.it_access_report(store, as_of="2026-05-20", renewal_window_days=30)
    totals = report["totals"]
    assert totals["active_grants"] == 1
    assert totals["inactive_staff_grants"] == 1
    assert totals["renewal_due"] == 1
    assert totals["review_overdue"] == 1
    assert totals["annual_cost_cents"] == 120_000
    assert report["inactive_staff_grants"][0]["staff_name"] == "Ana Ruiz"
    with pytest.raises(RuleError):
        it_access.grant_access(
            store, ACTOR, system_id=system["id"], staff_id=clinic["attorney"]["id"]
        )


def test_deprovision_staff_revokes_everything(clinic):
    store = clinic["store"]
    first = _system(clinic, licence_seats=5)
    second = _system(
        clinic, name="Mail Suite", category="email", criticality="important", licence_seats=5
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=first["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=second["id"],
        staff_id=clinic["attorney"]["id"],
        granted_on="2026-01-10",
    )
    it_access.grant_access(
        store,
        ACTOR,
        system_id=first["id"],
        staff_id=clinic["supervisor"]["id"],
        granted_on="2026-01-10",
    )
    result = it_access.deprovision_staff(
        store, ACTOR, staff_id=clinic["attorney"]["id"], reason="Leaving", on="2026-02-01"
    )
    assert result["revoked"] == 2
    assert sorted(result["systems"]) == ["Case Manager Pro", "Mail Suite"]
    remaining = it_access.list_grants(store, status="active")
    assert [g["staff_id"] for g in remaining] == [clinic["supervisor"]["id"]]
    again = it_access.deprovision_staff(
        store, ACTOR, staff_id=clinic["attorney"]["id"], reason="Leaving", on="2026-02-02"
    )
    assert again["revoked"] == 0


def test_renewal_window_is_clinic_choice_never_invented(clinic):
    store = clinic["store"]
    _system(clinic)  # licence renewal 2026-06-01
    # 2026-05-20 is 12 days before renewal, by hand.
    listed = it_access.list_systems(store, as_of="2026-05-20", renewal_window_days=10)
    assert listed[0]["renewal_due"] is False
    listed = it_access.list_systems(store, as_of="2026-05-20", renewal_window_days=12)
    assert listed[0]["renewal_due"] is True
    listed = it_access.list_systems(store, as_of="2026-05-20")
    assert listed[0]["renewal_due"] is None  # not assessed, never 45
    assert listed[0]["renewal_overdue"] is False
    listed = it_access.list_systems(store, as_of="2026-06-05")
    assert listed[0]["renewal_overdue"] is True  # a fact, no window needed
    report = it_access.it_access_report(store, as_of="2026-05-20", renewal_window_days=30)
    assert report["renewal_window_days"] == 30
    assert report["totals"]["renewal_due"] == 1
    report = it_access.it_access_report(store, as_of="2026-05-20", renewal_window_days=None)
    assert report["renewal_window_days"] is None
    assert report["totals"]["renewal_due"] == 0
    with pytest.raises(ValidationError, match="renewal_window_days"):
        it_access.list_systems(store, as_of="2026-05-20", renewal_window_days=-1)
    with pytest.raises(ValidationError, match="renewal_window_days"):
        it_access.it_access_report(store, as_of="2026-05-20", renewal_window_days=True)
