"""Community legal education: modules, sessions, waitlist, report."""

import pytest

from casebridge import education
from casebridge.errors import ConflictError, RuleError, StateError
from tests.conftest import ACTOR, make_person


def make_module(store, **kwargs):
    defaults = {
        "title": "Tenant rights basics",
        "topic": "housing",
        "learning_outcomes": "Know notice periods",
        "review_due_on": "2027-01-01",
    }
    defaults.update(kwargs)
    return education.create_module(store, ACTOR, **defaults)


def active_module(store, **kwargs):
    module = make_module(store, **kwargs)
    return education.transition_module(
        store, ACTOR, module["id"], to_status="active", on="2026-01-01"
    )


def make_session(clinic, module=None, **kwargs):
    store = clinic["store"]
    defaults = {
        "title": "Housing session",
        "starts_at": "2026-02-01T10:00:00+00:00",
        "ends_at": "2026-02-01T12:00:00+00:00",
        "facilitator_staff_id": clinic["attorney"]["id"],
        "capacity": 2,
    }
    if module is not None:
        defaults["module_id"] = module["id"]
    defaults.update(kwargs)
    return education.create_session(store, ACTOR, **defaults)


def test_module_activation_gates(clinic):
    store = clinic["store"]
    bare = education.create_module(store, ACTOR, title="Bare")
    with pytest.raises(RuleError, match="learning outcomes"):
        education.transition_module(store, ACTOR, bare["id"], to_status="active")
    no_review = make_module(store, title="No review", review_due_on=None)
    with pytest.raises(RuleError, match="review due"):
        education.transition_module(store, ACTOR, no_review["id"], to_status="active")
    module = active_module(store)
    assert module["status"] == "active"
    assert module["reviewed_on"] == "2026-01-01"
    with pytest.raises(ConflictError):
        make_module(store)
    with pytest.raises(StateError):
        education.transition_module(store, ACTOR, module["id"], to_status="draft")
    retired = education.transition_module(store, ACTOR, module["id"], to_status="retired")
    assert retired["status"] == "retired"
    with pytest.raises(StateError):
        education.review_module(store, ACTOR, module["id"], review_due_on="2028-01-01")


def test_module_review(clinic):
    store = clinic["store"]
    module = active_module(store)
    with pytest.raises(RuleError, match="after the review"):
        education.review_module(
            store, ACTOR, module["id"], review_due_on="2026-01-01", on="2026-06-01"
        )
    reviewed = education.review_module(
        store, ACTOR, module["id"], review_due_on="2028-06-01", on="2026-06-01"
    )
    assert reviewed["review_due_on"] == "2028-06-01"
    assert education.list_modules(store, status="active")[0]["id"] == module["id"]


def test_session_confirm_requires_active_reviewed_module(clinic):
    store = clinic["store"]
    draft = make_module(store)
    session = make_session(clinic, module=draft)
    assert session["topic"] == "housing"
    with pytest.raises(RuleError, match="must be active"):
        education.transition_session(store, ACTOR, session["id"], to_status="confirmed")
    education.transition_module(store, ACTOR, draft["id"], to_status="active", on="2026-01-01")
    confirmed = education.transition_session(store, ACTOR, session["id"], to_status="confirmed")
    assert confirmed["status"] == "confirmed"


def test_session_confirm_blocked_when_review_due_before_session(clinic):
    store = clinic["store"]
    module = active_module(store, review_due_on="2026-01-15")
    session = make_session(clinic, module=module)
    with pytest.raises(RuleError, match="review falls due"):
        education.transition_session(store, ACTOR, session["id"], to_status="confirmed")


def test_session_validation_and_facilitator_clash(clinic):
    store = clinic["store"]
    with pytest.raises(RuleError, match="ends_at"):
        make_session(clinic, ends_at="2026-02-01T09:00:00+00:00")
    make_session(clinic)
    with pytest.raises(ConflictError, match="facilitator"):
        make_session(
            clinic,
            title="Clash",
            starts_at="2026-02-01T11:00:00+00:00",
            ends_at="2026-02-01T13:00:00+00:00",
        )
    no_facilitator = make_session(
        clinic,
        title="Unled",
        starts_at="2026-03-01T10:00:00+00:00",
        ends_at="2026-03-01T12:00:00+00:00",
        facilitator_staff_id=None,
    )
    with pytest.raises(RuleError, match="facilitator"):
        education.transition_session(store, ACTOR, no_facilitator["id"], to_status="confirmed")
    with pytest.raises(RuleError, match="reason"):
        education.transition_session(store, ACTOR, no_facilitator["id"], to_status="cancelled")
    cancelled = education.transition_session(
        store, ACTOR, no_facilitator["id"], to_status="cancelled", cancel_reason="venue closed"
    )
    assert cancelled["cancel_reason"] == "venue closed"


def test_series_creation_and_atomic_clash(clinic):
    store = clinic["store"]
    result = education.create_series(
        store,
        ACTOR,
        title="Weekly housing",
        first_starts_at="2026-02-02T10:00:00+00:00",
        duration_minutes=90,
        occurrences=4,
        facilitator_staff_id=clinic["attorney"]["id"],
    )
    assert result["count"] == 4
    assert len({s["series_key"] for s in result["sessions"]}) == 1
    with pytest.raises(ConflictError):
        education.create_series(
            store,
            ACTOR,
            title="Weekly housing",
            first_starts_at="2026-02-02T10:30:00+00:00",
            duration_minutes=90,
            occurrences=2,
            facilitator_staff_id=clinic["attorney"]["id"],
        )
    assert len(education.list_sessions(store)) == 4


def test_registration_waitlist_promotion_and_attendance(clinic):
    store = clinic["store"]
    module = active_module(store)
    session = make_session(clinic, module=module, capacity=1)
    education.transition_session(store, ACTOR, session["id"], to_status="confirmed")
    first_person = make_person(store, name="First")
    second_person = make_person(store, name="Second")
    first = education.register(
        store, ACTOR, session_id=session["id"], person_id=first_person["id"], confidence_before=2
    )
    second = education.register(
        store, ACTOR, session_id=session["id"], person_id=second_person["id"], confidence_before=3
    )
    assert first["status"] == "registered"
    assert second["status"] == "waitlisted"
    with pytest.raises(ConflictError, match="already registered"):
        education.register(store, ACTOR, session_id=session["id"], person_id=first_person["id"])
    resolved = education.resolve_registration(store, ACTOR, first["id"], to_status="cancelled")
    assert resolved["promoted_from_waitlist"] == 1
    regs = education.list_registrations(store, session_id=session["id"])
    assert regs[1]["status"] == "registered"
    attended = education.resolve_registration(
        store,
        ACTOR,
        second["id"],
        to_status="attended",
        confidence_after=5,
        satisfaction=4,
        follow_up_needed=True,
    )
    assert attended["confidence_after"] == 5
    delivered = education.transition_session(
        store, ACTOR, session["id"], to_status="delivered", on="2026-02-01"
    )
    assert delivered["actual_attendance"] == 1
    with pytest.raises(StateError):
        education.register(store, ACTOR, session_id=session["id"], display_name="Late")


def test_registration_rules(clinic):
    store = clinic["store"]
    session = make_session(clinic)
    with pytest.raises(RuleError, match="person_id or"):
        education.register(store, ACTOR, session_id=session["id"])
    reg = education.register(store, ACTOR, session_id=session["id"], display_name="Walk-in")
    with pytest.raises(RuleError, match="only for attendees"):
        education.resolve_registration(store, ACTOR, reg["id"], to_status="no_show", satisfaction=5)
    with pytest.raises(RuleError, match="waitlist"):
        education.resolve_registration(store, ACTOR, reg["id"], to_status="waitlisted")
    education.resolve_registration(store, ACTOR, reg["id"], to_status="no_show")
    with pytest.raises(StateError):
        education.resolve_registration(store, ACTOR, reg["id"], to_status="attended")


def test_education_report(clinic):
    store = clinic["store"]
    module = active_module(store, review_due_on="2026-01-10")
    session = make_session(clinic, module=module, capacity=10, language="es")
    # Confirm before the review falls due relative to session date is
    # blocked, so review the module forward first.
    education.review_module(store, ACTOR, module["id"], review_due_on="2026-12-01", on="2026-01-05")
    education.transition_session(store, ACTOR, session["id"], to_status="confirmed")
    reg = education.register(
        store, ACTOR, session_id=session["id"], display_name="Ana", confidence_before=2
    )
    education.resolve_registration(
        store, ACTOR, reg["id"], to_status="attended", confidence_after=4, satisfaction=5
    )
    education.transition_session(
        store, ACTOR, session["id"], to_status="delivered", on="2026-02-01", actual_attendance=8
    )
    stale = make_session(
        clinic,
        title="Stale",
        starts_at="2026-01-20T10:00:00+00:00",
        ends_at="2026-01-20T12:00:00+00:00",
    )
    report = education.education_report(store, as_of="2027-01-01")
    assert report["totals"]["delivered"] == 1
    assert report["totals"]["total_attendance"] == 8
    assert report["mean_confidence_gain"] == 2.0
    assert report["mean_satisfaction"] == 5.0
    assert report["attendance_by_language"] == {"es": 8}
    assert report["by_topic"][0]["topic"] == "housing"
    assert report["overdue_open_sessions"][0]["id"] == stale["id"]
    assert report["modules_review_overdue"][0]["id"] == module["id"]
    listed = education.list_sessions(store, status="delivered", topic="housing")
    assert listed[0]["booked"] == 1
