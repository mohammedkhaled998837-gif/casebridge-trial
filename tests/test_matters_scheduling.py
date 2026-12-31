import pytest
from conftest import ACTOR, make_matter

from casebridge import matters, reports, scheduling
from casebridge.errors import ConflictError, RuleError, StateError, ValidationError

START = "2026-01-12T10:00:00+00:00"
END = "2026-01-12T11:00:00+00:00"


def settle_documents(store, matter):
    for doc in matter["documents"]:
        matters.receive_document(store, ACTOR, doc["id"], received_on="2026-01-10")
        matters.verify_document(store, ACTOR, doc["id"], verified_by=1)


def test_document_lifecycle_and_verify_requires_received(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    doc = matter["documents"][0]
    with pytest.raises(StateError):
        matters.verify_document(store, ACTOR, doc["id"], verified_by=1)
    received = matters.receive_document(store, ACTOR, doc["id"], received_on="2026-01-10")
    assert received["status"] == "received"
    verified = matters.verify_document(store, ACTOR, doc["id"], verified_by=1)
    assert verified["status"] == "verified"
    with pytest.raises(StateError):
        matters.waive_document(store, ACTOR, doc["id"], reason="no longer needed")


def test_duplicate_document_name_refused_case_insensitively(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    with pytest.raises(RuleError, match="already on"):
        matters.add_document(store, ACTOR, matter_id=matter["id"], name="photo identification")


def test_close_blocked_by_pending_deadline_and_unverified_docs(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="File response",
        kind="filing",
        due_on="2026-02-01",
        owner_id=1,
    )
    with pytest.raises(RuleError, match="cannot close"):
        matters.close_matter(store, ACTOR, matter["id"], closed_on="2026-01-20", reason="Resolved")
    settle_documents(store, matter)
    with pytest.raises(RuleError, match="1 pending deadline"):
        matters.close_matter(store, ACTOR, matter["id"], closed_on="2026-01-20", reason="Resolved")
    deadline = matters.list_deadlines(store, matter_id=matter["id"])[0]
    matters.resolve_deadline(store, ACTOR, deadline["id"], outcome="done", on="2026-01-19")
    closed = matters.close_matter(
        store, ACTOR, matter["id"], closed_on="2026-01-20", reason="Resolved"
    )
    assert closed["status"] == "closed"
    with pytest.raises(StateError):
        matters.add_deadline(
            store, ACTOR, matter_id=matter["id"], title="Late", kind="internal", due_on="2026-03-01"
        )


def test_missed_deadline_requires_note(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    deadline = matters.add_deadline(
        store, ACTOR, matter_id=matter["id"], title="Hearing", kind="hearing", due_on="2026-02-01"
    )
    with pytest.raises(RuleError, match="requires a note"):
        matters.resolve_deadline(store, ACTOR, deadline["id"], outcome="missed", on="2026-02-02")
    resolved = matters.resolve_deadline(
        store,
        ACTOR,
        deadline["id"],
        outcome="missed",
        on="2026-02-02",
        note="Court rescheduled; new date requested",
    )
    assert resolved["status"] == "missed"


def test_hold_resume_state_machine(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    with pytest.raises(StateError):
        matters.resume_matter(store, ACTOR, matter["id"])
    held = matters.hold_matter(store, ACTOR, matter["id"], reason="Waiting on client")
    assert held["status"] == "on_hold"
    resumed = matters.resume_matter(store, ACTOR, matter["id"])
    assert resumed["status"] == "open"


def book(clinic, person, matter, **overrides):
    kwargs = dict(
        person_id=person["id"],
        staff_id=clinic["attorney"]["id"],
        starts_at=START,
        ends_at=END,
        purpose="Case review",
        max_appointment_hours=4,
        matter_id=matter["id"],
    )
    kwargs.update(overrides)
    return scheduling.book_appointment(clinic["store"], ACTOR, **kwargs)


def test_appointment_overlap_refused_for_staff_and_client(clinic):
    person, _, matter = make_matter(clinic)
    book(clinic, person, matter)
    with pytest.raises(ConflictError, match="staff already has"):
        book(
            clinic,
            person,
            matter,
            starts_at="2026-01-12T10:30:00+00:00",
            ends_at="2026-01-12T11:30:00+00:00",
        )
    # Back-to-back is fine.
    later = book(clinic, person, matter, starts_at=END, ends_at="2026-01-12T12:00:00+00:00")
    assert later["status"] == "scheduled"
    # Cancelling frees the slot.
    scheduling.resolve_appointment(clinic["store"], ACTOR, later["id"], outcome="cancelled")
    again = book(clinic, person, matter, starts_at=END, ends_at="2026-01-12T12:00:00+00:00")
    assert again["status"] == "scheduled"


def test_interpreter_required_and_matched_by_language_and_mode(clinic):
    # Client speaks Portuguese; attorney speaks en/es; interpreter es/pt in person/phone.
    person, _, matter = make_matter(clinic, name="Joao Silva", language="pt")
    with pytest.raises(RuleError, match="interpreter is required"):
        book(clinic, person, matter)
    with pytest.raises(RuleError, match="does not work by video"):
        book(clinic, person, matter, mode="video", interpreter_id=clinic["interpreter"]["id"])
    booked = book(clinic, person, matter, mode="phone", interpreter_id=clinic["interpreter"]["id"])
    assert booked["interpreter_id"] == clinic["interpreter"]["id"]
    # The interpreter cannot be double-booked either.
    person2, _, matter2 = make_matter(clinic, name="Maria Silva", language="pt")
    from casebridge import intakes

    other_staff = intakes.add_staff(
        clinic["store"], ACTOR, name="Ben Cole", role="paralegal", languages="en", capacity=20
    )
    with pytest.raises(ConflictError, match="interpreter already has"):
        scheduling.book_appointment(
            clinic["store"],
            ACTOR,
            person_id=person2["id"],
            staff_id=other_staff["id"],
            starts_at=START,
            ends_at=END,
            purpose="Intake follow-up",
            max_appointment_hours=4,
            mode="phone",
            matter_id=matter2["id"],
            interpreter_id=clinic["interpreter"]["id"],
        )


def test_appointment_time_validation(clinic):
    person, _, matter = make_matter(clinic)
    with pytest.raises(ValidationError):
        book(clinic, person, matter, ends_at=START)
    with pytest.raises(ValidationError, match="timezone"):
        book(clinic, person, matter, starts_at="2026-01-12T10:00:00")
    with pytest.raises(ValidationError, match="max_appointment_hours=4"):
        book(clinic, person, matter, ends_at="2026-01-13T11:00:00+00:00")


def test_referral_flow_marks_intake_and_enforces_transitions(clinic):
    from conftest import make_person

    from casebridge import intakes

    store = clinic["store"]
    person = make_person(store, name="Referred Person")
    intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=person["id"],
        issue_area="immigration",
        summary="Needs specialist",
        received_on="2026-01-05",
    )
    referral = scheduling.add_referral(
        store,
        ACTOR,
        organisation="Regional Legal Network",
        reason="Specialist area",
        sent_on="2026-01-06",
        intake_id=intake["id"],
        follow_up_on="2026-01-20",
    )
    assert intakes.get_intake(store, intake["id"])["status"] == "referred"
    with pytest.raises(StateError):
        scheduling.update_referral(store, ACTOR, referral["id"], status="sent")
    accepted = scheduling.update_referral(store, ACTOR, referral["id"], status="accepted")
    assert accepted["status"] == "accepted"
    with pytest.raises(RuleError, match="outcome"):
        scheduling.update_referral(store, ACTOR, referral["id"], status="completed")
    done = scheduling.update_referral(
        store, ACTOR, referral["id"], status="completed", outcome="Client taken on"
    )
    assert done["status"] == "completed"
    with pytest.raises(StateError):
        scheduling.update_referral(store, ACTOR, referral["id"], status="accepted")


def test_reports_aggregate_real_data(clinic, desk_on):
    desk_on("2026-01-10")
    store = clinic["store"]
    person, _, matter = make_matter(clinic)
    matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="Overdue filing",
        kind="filing",
        due_on="2026-01-08",
        owner_id=1,
    )
    matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="Upcoming hearing",
        kind="hearing",
        due_on="2026-01-15",
        owner_id=1,
    )
    book(clinic, person, matter)
    summary = reports.summary(store, today="2026-01-10")
    assert summary["matters_by_status"] == {"open": 1}
    assert summary["deadlines_overdue"] == 1
    assert summary["appointments_scheduled"] == 1
    assert summary["documents_outstanding"] == 4
    deadline_report = reports.deadline_report(store, today="2026-01-10", within_days=14)
    assert [d["title"] for d in deadline_report["overdue"]] == ["Overdue filing"]
    assert deadline_report["overdue"][0]["days_until_due"] == -2
    assert [d["title"] for d in deadline_report["upcoming"]] == ["Upcoming hearing"]
    caseload = reports.caseload(store)
    ana = next(c for c in caseload if c["name"] == "Ana Ruiz")
    assert ana["open_matters"] == 1
    assert ana["utilisation_percent"] == 50.0
    funnel = reports.intake_funnel(store)
    assert funnel["total"] == 1
    assert funnel["acceptance_percent"] == 100.0
