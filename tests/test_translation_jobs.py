"""Written translation jobs: lifecycle, independent check, reporting."""

import pytest

from casebridge import translation_jobs
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR, make_person


def _job(clinic, **overrides):
    kwargs = {
        "code": "TR-1",
        "requested_by_staff_id": clinic["attorney"]["id"],
        "source_language": "en",
        "target_language": "ar",
        "due_on": "2026-12-10",
        "document_kind": "letter",
        "word_count": 1000,
        "quoted_cost_cents": 12000,
    }
    kwargs.update(overrides)
    return translation_jobs.add_job(clinic["store"], ACTOR, **kwargs)


def test_job_lifecycle_and_derived_cost(clinic):
    store = clinic["store"]
    person = make_person(store)
    job = _job(clinic, person_id=person["id"])
    assert job["status"] == "requested"
    assert job["cost_per_word_cents"] is None
    translation_jobs.start_job(store, ACTOR, job["id"])
    delivered = translation_jobs.deliver_job(
        store, ACTOR, job["id"], on="2026-12-09", actual_cost_cents=15000
    )
    assert delivered["awaiting_check"] is True
    assert delivered["cost_per_word_cents"] == 15.0
    assert delivered["variance_cents"] == 3000
    checked = translation_jobs.check_job(
        store, ACTOR, job["id"], checked_by_staff_id=clinic["supervisor"]["id"], on="2026-12-09"
    )
    assert checked["status"] == "checked"
    with pytest.raises(StateError):
        translation_jobs.check_job(
            store, ACTOR, job["id"], checked_by_staff_id=clinic["supervisor"]["id"]
        )


def test_checker_cannot_be_requester(clinic):
    store = clinic["store"]
    job = _job(clinic)
    translation_jobs.deliver_job(store, ACTOR, job["id"], on="2026-12-09")
    with pytest.raises(RuleError):
        translation_jobs.check_job(
            store, ACTOR, job["id"], checked_by_staff_id=clinic["attorney"]["id"]
        )


def test_same_language_and_duplicate_code_refused(clinic):
    with pytest.raises(ValidationError):
        _job(clinic, target_language="en")
    _job(clinic)
    with pytest.raises(RuleError):
        _job(clinic)


def test_cancel_and_overdue_report(clinic, desk_on):
    desk_on("2026-12-05")
    store = clinic["store"]
    late = _job(clinic, code="TR-LATE", due_on="2026-12-01")
    other = _job(clinic, code="TR-2", target_language="ur")
    translation_jobs.cancel_job(store, ACTOR, other["id"], reason="no longer needed")
    report = translation_jobs.translation_report(store, as_of="2026-12-05")
    assert report["totals"]["overdue"] == 1
    assert report["overdue"][0]["job_id"] == late["id"]
    assert report["totals"]["cancelled"] == 1
    assert "en->ar" in report["by_language_pair"]
    assert "en->ur" not in report["by_language_pair"]
    with pytest.raises(StateError):
        translation_jobs.cancel_job(store, ACTOR, other["id"], reason="again")


def test_extend_due_only_later(clinic):
    store = clinic["store"]
    job = _job(clinic)
    extended = translation_jobs.extend_due(
        store, ACTOR, job["id"], due_on="2026-12-20", reason="supplier delay"
    )
    assert extended["due_on"] == "2026-12-20"
    with pytest.raises(ValidationError):
        translation_jobs.extend_due(store, ACTOR, job["id"], due_on="2026-12-15", reason="earlier")


def test_translation_cost_enters_on_delivery(clinic, desk_on):
    store = clinic["store"]
    desk_on("2026-11-30")
    job = _job(clinic)
    before = translation_jobs.translation_report(store)
    assert before["totals"]["actual_cost_cents"] == 0 and not before["overdue"]
    desk_on("2026-12-11")
    assert translation_jobs.translation_report(store)["totals"]["overdue"] == 1
    translation_jobs.deliver_job(store, ACTOR, job["id"], actual_cost_cents=15000)
    desk_on("2026-12-12")
    translation_jobs.check_job(
        store, ACTOR, job["id"], checked_by_staff_id=clinic["supervisor"]["id"]
    )
    assert translation_jobs.translation_report(store, as_of="2026-11-30") == before
    delivered = translation_jobs.translation_report(store, as_of="2026-12-11")
    assert delivered["totals"]["actual_cost_cents"] == 15000
    assert len(delivered["awaiting_check"]) == 1
    assert not translation_jobs.translation_report(store)["awaiting_check"]
