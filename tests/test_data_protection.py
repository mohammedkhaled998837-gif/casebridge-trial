"""Data protection: request deadlines, identity gate, breach handling."""

import pytest

from casebridge import data_protection as dp, matters, original_documents, retention
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_matter, make_person


def _request(clinic, **kw):
    kw.setdefault("kind", "access")
    kw.setdefault("requester_name", "Sam Lee")
    kw.setdefault("received_on", "2026-01-05")
    return dp.add_request(clinic["store"], ACTOR, **kw)


def test_request_reference_due_date_and_identity_gate(clinic):
    person = make_person(clinic["store"])
    request = _request(clinic, person_id=person["id"], assigned_staff_id=clinic["attorney"]["id"])
    assert request["reference"] == "DP-0001"
    assert request["due_on"] == "2026-02-04"
    store = clinic["store"]
    with pytest.raises(RuleError):  # completion needs verified identity
        dp.transition_request(
            store, ACTOR, request["id"], to_status="completed", on="2026-01-20", outcome_note="Sent"
        )
    pending = dp.transition_request(
        store, ACTOR, request["id"], to_status="identity_pending", on="2026-01-06"
    )
    assert pending["status"] == "identity_pending"
    with pytest.raises(RuleError):
        dp.transition_request(store, ACTOR, request["id"], to_status="in_progress", on="2026-01-07")
    verified = dp.verify_identity(
        store, ACTOR, request["id"], method="Passport seen in person", on="2026-01-08"
    )
    assert verified["status"] == "in_progress"
    with pytest.raises(RuleError):
        dp.verify_identity(store, ACTOR, request["id"], method="Again", on="2026-01-09")
    with pytest.raises(ValidationError):
        dp.transition_request(store, ACTOR, request["id"], to_status="completed", on="2026-01-20")
    done = dp.transition_request(
        store,
        ACTOR,
        request["id"],
        to_status="completed",
        on="2026-01-20",
        outcome_note="Records sent by tracked post",
    )
    assert done["status"] == "completed" and not done["open"]
    with pytest.raises(StateError):
        dp.transition_request(store, ACTOR, request["id"], to_status="withdrawn", on="2026-01-21")


def test_extension_rules_and_overdue(clinic):
    request = _request(clinic, kind="erasure", reference="dp-custom")
    assert request["reference"] == "DP-CUSTOM"
    store = clinic["store"]
    with pytest.raises(RuleError):
        _request(clinic, reference="DP-CUSTOM")
    extended = dp.extend_request(
        store,
        ACTOR,
        request["id"],
        extension_days=30,
        reason="Complex search across archives",
        on="2026-01-30",
    )
    assert extended["due_on"] == "2026-03-06"
    assert extended["extension_days"] == 30
    with pytest.raises(RuleError):  # cumulative cap
        dp.extend_request(
            store, ACTOR, request["id"], extension_days=31, reason="More", on="2026-02-01"
        )
    listed = dp.list_requests(store, as_of="2026-03-10")
    assert listed[0]["overdue"] and listed[0]["days_remaining"] == -4
    with pytest.raises(RuleError):  # too late to extend now
        dp.extend_request(
            store, ACTOR, request["id"], extension_days=10, reason="Late", on="2026-03-10"
        )
    dp.verify_identity(store, ACTOR, request["id"], method="Passport seen", on="2026-03-10")
    refused = dp.transition_request(
        store,
        ACTOR,
        request["id"],
        to_status="refused",
        on="2026-03-11",
        outcome_note="Legal hold applies; explained in writing",
    )
    assert refused["status"] == "refused"


def _breach(clinic, **kw):
    kw.setdefault("summary", "Case summary emailed to wrong recipient")
    kw.setdefault("discovered_on", "2026-02-01")
    kw.setdefault("category", "misdirected_disclosure")
    kw.setdefault("severity", "high")
    kw.setdefault("affected_count", 1)
    kw.setdefault("owner_staff_id", clinic["supervisor"]["id"])
    return dp.add_breach(clinic["store"], ACTOR, **kw)


def test_breach_lifecycle_and_closure_gates(clinic):
    breach = _breach(clinic)
    assert breach["reference"] == "BR-0001"
    assert breach["regulator_due_on"] == "2026-02-04"
    store = clinic["store"]
    with pytest.raises(ValidationError):  # containment needs a note
        dp.transition_breach(store, ACTOR, breach["id"], to_status="contained", on="2026-02-01")
    contained = dp.transition_breach(
        store,
        ACTOR,
        breach["id"],
        to_status="contained",
        on="2026-02-01",
        note="Recipient confirmed deletion",
    )
    assert contained["contained_on"] == "2026-02-01"
    with_action = dp.add_breach_action(
        store,
        ACTOR,
        breach_id=breach["id"],
        title="Retrain intake team on recipient checks",
        due_on="2026-02-15",
        owner_staff_id=clinic["supervisor"]["id"],
    )
    action_id = with_action["actions"][0]["id"]
    with pytest.raises(RuleError):  # open action blocks closure
        dp.transition_breach(
            store,
            ACTOR,
            breach["id"],
            to_status="closed",
            on="2026-02-03",
            root_cause="Autocomplete picked wrong address",
            regulator_notified_on="2026-02-03",
        )
    dp.resolve_breach_action(
        store,
        ACTOR,
        action_id,
        status="done",
        evidence="Training delivered 2026-02-10",
        on="2026-02-10",
    )
    with pytest.raises(RuleError):  # high severity needs regulator notification
        dp.transition_breach(
            store,
            ACTOR,
            breach["id"],
            to_status="closed",
            on="2026-02-11",
            root_cause="Autocomplete picked wrong address",
        )
    closed = dp.transition_breach(
        store,
        ACTOR,
        breach["id"],
        to_status="closed",
        on="2026-02-11",
        root_cause="Autocomplete picked wrong address",
        regulator_notified_on="2026-02-03",
        subjects_notified_on="2026-02-04",
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        dp.add_breach_action(
            store, ACTOR, breach_id=breach["id"], title="Late", due_on="2026-03-01"
        )


def test_breach_listing_hides_summary_and_report(clinic):
    _request(clinic)
    _breach(clinic, severity="critical", affected_count=25)
    store = clinic["store"]
    listed = dp.list_breaches(store, as_of="2026-02-10")
    assert "summary" not in listed[0] and "root_cause" not in listed[0]
    assert listed[0]["regulator_overdue"]
    report = dp.data_protection_report(store, as_of="2026-02-10")
    totals = report["totals"]
    assert totals["open_requests"] == 1
    assert totals["requests_due_7d"] == 0  # due 2026-02-04, already overdue
    assert totals["overdue_requests"] == 1
    assert totals["regulator_overdue"] == 1
    assert totals["unnotified_high_severity"] == 1
    assert totals["people_affected_open"] == 25
    assert report["requests_by_kind"]["access"] == 1


def _verified_erasure(clinic, person_id):
    request = _request(clinic, kind="erasure", person_id=person_id)
    dp.verify_identity(
        clinic["store"], ACTOR, request["id"], method="Passport seen", on="2026-01-08"
    )
    return request


def test_erasure_blocked_by_legal_hold_and_held_original(clinic):
    store = clinic["store"]
    person, _intake, matter = make_matter(clinic)
    matters.close_matter(
        store,
        ACTOR,
        matter["id"],
        closed_on="2026-01-31",
        reason="work complete",
        force_reason="documents settled verbally",
        outcome_code="advice_only",
    )
    retention.seed_default_policies(store, ACTOR)
    retention.generate_schedule(store, ACTOR)
    item = retention.list_items(store, record_type="matter")[0]
    retention.place_hold(
        store,
        ACTOR,
        item["id"],
        reason="audit request",
        placed_by=clinic["supervisor"]["id"],
        placed_on="2026-02-01",
    )
    held_request = _verified_erasure(clinic, person["id"])
    with pytest.raises(RuleError, match="legal hold"):
        dp.transition_request(
            store,
            ACTOR,
            held_request["id"],
            to_status="completed",
            on="2026-02-02",
            outcome_note="Erased",
        )
    assert (
        store.conn.execute(
            "SELECT full_name FROM persons WHERE id = ?", (person["id"],)
        ).fetchone()[0]
        == person["full_name"]
    )
    assert dp.list_requests(store)[0]["status"] == "in_progress"

    other = make_person(store, name="Jo Kim")
    original = original_documents.register_document(
        store,
        ACTOR,
        reference="ORIG-HELD",
        kind="passport",
        received_by_staff_id=clinic["attorney"]["id"],
        storage_location="Safe shelf 2",
        person_id=other["id"],
        received_on="2026-01-06",
    )
    custody_request = _verified_erasure(clinic, other["id"])
    with pytest.raises(RuleError, match="original document.*custody"):
        dp.transition_request(
            store,
            ACTOR,
            custody_request["id"],
            to_status="completed",
            on="2026-02-02",
            outcome_note="Erased",
        )
    assert (
        store.conn.execute("SELECT full_name FROM persons WHERE id = ?", (other["id"],)).fetchone()[
            0
        ]
        == "Jo Kim"
    )

    original_documents.return_document(
        store,
        ACTOR,
        original["id"],
        staff_id=clinic["attorney"]["id"],
        returned_to="Jo Kim",
        identity_checked=True,
        on="2026-02-03",
    )
    done = dp.transition_request(
        store,
        ACTOR,
        custody_request["id"],
        to_status="completed",
        on="2026-02-03",
        outcome_note="Erased after original returned",
    )
    assert done["status"] == "completed"
