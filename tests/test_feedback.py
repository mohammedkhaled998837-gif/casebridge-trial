"""Anonymised feedback surveys and aggregate reporting."""

import pytest

from casebridge import feedback, funding
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


def _open_survey(clinic, **kwargs):
    survey = feedback.create_survey(
        clinic["store"],
        ACTOR,
        title="Spring satisfaction",
        opens_on="2026-03-01",
        closes_on="2026-03-31",
        response_target=20,
        **kwargs,
    )
    return feedback.transition_survey(
        clinic["store"], ACTOR, survey["id"], to_status="open", on="2026-03-01"
    )


def _respond(clinic, survey_id, overall=5, **kwargs):
    defaults = {
        "submitted_on": "2026-03-10",
        "access": 4,
        "communication": 5,
        "respect": 5,
        "would_recommend": True,
    }
    defaults.update(kwargs)
    return feedback.add_response(clinic["store"], ACTOR, survey_id, overall=overall, **defaults)


def test_survey_lifecycle_and_window(clinic):
    store = clinic["store"]
    survey = feedback.create_survey(store, ACTOR, title="Draft survey")
    with pytest.raises(StateError, match="responses are closed"):
        feedback.add_response(store, ACTOR, survey["id"], submitted_on="2026-03-10", overall=5)
    opened = _open_survey(clinic)
    with pytest.raises(ValidationError, match="before the survey opens_on"):
        _respond(clinic, opened["id"], submitted_on="2026-02-01")
    with pytest.raises(ValidationError, match="after the survey closes_on"):
        _respond(clinic, opened["id"], submitted_on="2026-04-01")
    feedback.transition_survey(store, ACTOR, opened["id"], to_status="closed", on="2026-03-31")
    with pytest.raises(StateError):
        _respond(clinic, opened["id"])
    with pytest.raises(StateError):
        feedback.transition_survey(store, ACTOR, opened["id"], to_status="open")


def test_token_dedup_without_storing_token(clinic):
    survey = _open_survey(clinic)
    form_code = "form-001"
    first = _respond(clinic, survey["id"], token=form_code)
    assert "token_hash" not in first
    stored = (
        clinic["store"]
        .conn.execute("SELECT token_hash FROM feedback_responses WHERE id = ?", (first["id"],))
        .fetchone()[0]
    )
    assert stored != "form-001" and len(stored) == 64
    with pytest.raises(RuleError, match="already been counted"):
        _respond(clinic, survey["id"], token=form_code)
    # Tokenless responses are always accepted.
    _respond(clinic, survey["id"])
    _respond(clinic, survey["id"])
    assert feedback.get_survey(clinic["store"], survey["id"])["response_count"] == 3


def test_rating_validation(clinic):
    survey = _open_survey(clinic)
    with pytest.raises(ValidationError, match="between 1 and 5"):
        _respond(clinic, survey["id"], overall=6)
    with pytest.raises(ValidationError, match="between 1 and 5"):
        _respond(clinic, survey["id"], access=0)


def test_report_aggregates_and_suppression(clinic):
    store = clinic["store"]
    programme = funding.add_programme(store, ACTOR, name="Housing Clinic", issue_area="housing")
    survey = _open_survey(clinic, programme_id=programme["id"], issue_area="housing")
    for score in (5, 5, 4, 5, 4, 5):
        _respond(clinic, survey["id"], overall=score, language="en")
    _respond(
        clinic,
        survey["id"],
        overall=2,
        language="pt",
        would_recommend=False,
        comment="Waited a long time",
    )
    report = feedback.feedback_report(store, survey["id"], small_cell_threshold=5)
    assert report["responses"] == 7
    assert report["overall_average"] == round((5 + 5 + 4 + 5 + 4 + 5 + 2) / 7, 2)
    assert report["would_recommend_percent"] == round(100 * 6 / 7, 1)
    assert report["overall_distribution"]["5"] == 4
    assert report["target_percent"] == 35.0
    by_language = {row["language"]: row for row in report["by_language"]}
    assert by_language["en"]["suppressed"] is False
    assert by_language["pt"]["suppressed"] is True
    assert by_language["pt"]["responses"] is None
    # Comments are counted, never quoted, in the aggregate report.
    assert report["comments_recorded"] == 1
    assert "Waited" not in str(report)
    comments = feedback.list_comments(store, survey["id"])
    assert comments[0]["comment"] == "Waited a long time"


def test_empty_survey_report(clinic):
    survey = _open_survey(clinic)
    report = feedback.feedback_report(clinic["store"], survey["id"], small_cell_threshold=5)
    assert report["responses"] == 0
    assert report["overall_average"] is None
    assert report["by_language"] == []


def test_feedback_trend_and_csv(clinic, tmp_path):
    import os
    import stat

    survey = _open_survey(clinic)
    # Widen the window by using March responses only, two months via
    # a second survey would complicate; trend groups by month.
    _respond(clinic, survey["id"], overall=4, submitted_on="2026-03-05")
    _respond(clinic, survey["id"], overall=5, submitted_on="2026-03-20", language="pt")
    trend = feedback.feedback_trend(clinic["store"], survey["id"])
    assert trend == [
        {
            "month": "2026-03",
            "responses": 2,
            "overall_average": 4.5,
            "would_recommend_percent": 100.0,
        }
    ]
    out = tmp_path / "feedback.csv"
    result = feedback.write_feedback_csv(
        clinic["store"], survey["id"], str(out), small_cell_threshold=5
    )
    assert result["responses"] == 2
    text = out.read_text(encoding="utf-8")
    assert "by_month,2026-03,2,4.5,100.0" in text
    assert "suppressed" in text  # language cells below threshold
    assert stat.S_IMODE(os.stat(out).st_mode) == 0o600


def test_clone_survey(clinic):
    survey = _open_survey(clinic)
    _respond(clinic, survey["id"])
    clone = feedback.clone_survey(
        clinic["store"],
        ACTOR,
        survey["id"],
        title="Autumn satisfaction",
        opens_on="2026-09-01",
        closes_on="2026-09-30",
    )
    assert clone["status"] == "draft"
    assert clone["response_count"] == 0
    assert clone["response_target"] == 20
