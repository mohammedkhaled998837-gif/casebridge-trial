import pytest
from conftest import CHOICES

from casebridge import interpreter_qa as qa
from casebridge.errors import RuleError, StateError
from tests.conftest import ACTOR


def _qualify(clinic, expires="2027-01-01"):
    store = clinic["store"]
    credential = qa.add_credential(
        store,
        ACTOR,
        interpreter_id=clinic["interpreter"]["id"],
        reference="DPSI-123",
        issued_on="2025-01-01",
        expires_on=expires,
    )
    qa.verify_credential(store, ACTOR, credential["id"], on="2025-01-10")
    return credential


def test_eligibility_needs_qualification_and_review(clinic):
    store = clinic["store"]
    interp_id = clinic["interpreter"]["id"]
    result = qa.eligibility(store, interp_id, as_of="2026-02-01")
    assert result["eligible"] is False
    assert len(result["reasons"]) == 2
    _qualify(clinic)
    review = qa.record_review(
        store,
        ACTOR,
        interpreter_id=interp_id,
        accuracy=5,
        terminology=4,
        conduct=5,
        reviewer_staff_id=clinic["supervisor"]["id"],
        reviewed_on="2026-01-15",
    )
    assert review["result"] == "pass"
    assert qa.eligibility(store, interp_id, as_of="2026-02-01")["eligible"] is True


def test_expired_credential_and_verify_refusal(clinic):
    store = clinic["store"]
    credential = qa.add_credential(
        store,
        ACTOR,
        interpreter_id=clinic["interpreter"]["id"],
        issued_on="2024-01-01",
        expires_on="2025-01-01",
    )
    with pytest.raises(RuleError):
        qa.verify_credential(store, ACTOR, credential["id"], on="2025-06-01")
    expiring = qa.list_credentials(store, expiring_within_days=90, as_of="2024-12-01")
    assert [c["id"] for c in expiring] == [credential["id"]]
    assert qa.list_credentials(store, as_of="2025-06-01")[0]["expired"] is True


def test_review_result_derivation_and_feedback_block(clinic):
    store = clinic["store"]
    interp_id = clinic["interpreter"]["id"]
    _qualify(clinic)
    weak = qa.record_review(
        store,
        ACTOR,
        interpreter_id=interp_id,
        accuracy=3,
        terminology=3,
        conduct=4,
        reviewed_on="2026-01-01",
    )
    assert weak["result"] == "needs_support"
    failed = qa.record_review(
        store,
        ACTOR,
        interpreter_id=interp_id,
        accuracy=2,
        terminology=5,
        conduct=5,
        reviewed_on="2026-01-20",
    )
    assert failed["result"] == "fail"
    assert qa.eligibility(store, interp_id, as_of="2026-02-01")["eligible"] is False
    qa.record_review(
        store,
        ACTOR,
        interpreter_id=interp_id,
        accuracy=5,
        terminology=5,
        conduct=5,
        reviewed_on="2026-01-25",
    )
    feedback = qa.log_feedback(
        store, ACTOR, interpreter_id=interp_id, category="confidentiality", severity="high"
    )
    assert qa.eligibility(store, interp_id, as_of="2026-02-01")["eligible"] is False
    qa.resolve_feedback(store, ACTOR, feedback["id"], resolution="Retrained and observed")
    assert qa.eligibility(store, interp_id, as_of="2026-02-01")["eligible"] is True
    with pytest.raises(StateError):
        qa.resolve_feedback(store, ACTOR, feedback["id"], resolution="again")


def test_qa_report_language_coverage(clinic):
    store = clinic["store"]
    _qualify(clinic)
    qa.record_review(
        store,
        ACTOR,
        interpreter_id=clinic["interpreter"]["id"],
        accuracy=4,
        terminology=4,
        conduct=4,
        reviewed_on="2026-01-15",
    )
    report = qa.qa_report(store, as_of="2026-02-01", choices=CHOICES)
    assert report["eligible_count"] == 1
    assert report["eligible_by_language"] == {"es": 1, "pt": 1}
    assert qa.list_reviews(store, interpreter_id=clinic["interpreter"]["id"])


def test_deactivate_credential_removes_eligibility(clinic):
    store = clinic["store"]
    credential = _qualify(clinic)
    qa.record_review(
        store,
        ACTOR,
        interpreter_id=clinic["interpreter"]["id"],
        accuracy=5,
        terminology=5,
        conduct=5,
        reviewed_on="2026-01-15",
    )
    assert qa.eligibility(store, clinic["interpreter"]["id"], as_of="2026-02-01")["eligible"]
    qa.deactivate_credential(store, ACTOR, credential["id"])
    assert not qa.eligibility(store, clinic["interpreter"]["id"], as_of="2026-02-01")["eligible"]
    with pytest.raises(StateError):
        qa.deactivate_credential(store, ACTOR, credential["id"])
