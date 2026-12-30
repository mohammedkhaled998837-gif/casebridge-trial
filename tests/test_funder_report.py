import pytest
from conftest import ACTOR, make_matter

from casebridge import matters, reports
from casebridge.errors import RuleError, StateError, ValidationError


def close_with_outcome(clinic, matter, outcome="advice_only", closed_on="2026-02-05"):
    return matters.close_matter(
        clinic["store"],
        ACTOR,
        matter["id"],
        closed_on=closed_on,
        reason="Work complete",
        force_reason="documents settled verbally",
        outcome_code=outcome,
    )


def test_outcome_recorded_on_close_and_corrected(clinic):
    _p, _i, matter = make_matter(clinic)
    with pytest.raises(StateError):
        matters.record_outcome(
            clinic["store"],
            ACTOR,
            matter["id"],
            outcome_code="advice_only",
            recorded_on="2026-02-01",
        )
    closed = close_with_outcome(clinic, matter)
    assert closed["outcome_code"] == "advice_only"
    assert closed["outcome_recorded_on"] == "2026-02-05"
    corrected = matters.record_outcome(
        clinic["store"],
        ACTOR,
        matter["id"],
        outcome_code="negotiated_settlement",
        recorded_on="2026-02-06",
    )
    assert corrected["outcome_code"] == "negotiated_settlement"
    with pytest.raises(RuleError):
        matters.record_outcome(
            clinic["store"],
            ACTOR,
            matter["id"],
            outcome_code="advice_only",
            recorded_on="2026-02-01",
        )
    with pytest.raises(ValidationError):
        matters.record_outcome(
            clinic["store"], ACTOR, matter["id"], outcome_code="won_big", recorded_on="2026-02-06"
        )


def test_funder_report_anonymised_with_suppression(clinic):
    store = clinic["store"]
    for index in range(6):
        _p, _i, matter = make_matter(clinic, name=f"Housing Client {index}")
        if index < 5:
            close_with_outcome(clinic, matter)
    _p, _i, family = make_matter(clinic, name="Family Client", issue="family")
    close_with_outcome(clinic, family, outcome="referred_out")
    report = reports.funder_report(store, small_cell_threshold=5)
    assert report["anonymised"] is True
    assert report["intakes_total"] == 7
    assert report["intakes_by_issue"]["housing"] == {"count": 6}
    # Single family intake is a small cell: suppressed, not leaked.
    assert report["intakes_by_issue"]["family"] == {"count": None, "suppressed": True}
    assert report["matters_closed_total"] == 6
    assert report["matters_closed_by_outcome"]["advice_only"] == {"count": 5}
    assert report["matters_closed_by_outcome"]["referred_out"]["suppressed"] is True
    assert report["median_days_to_close"] == 30
    text = str(report)
    assert "Housing Client" not in text
    assert "Family Client" not in text


def test_funder_report_period_and_threshold(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    close_with_outcome(clinic, matter)
    report = reports.funder_report(store, since="2026-03-01", small_cell_threshold=1)
    assert report["intakes_total"] == 0
    assert report["matters_closed_total"] == 0
    assert report["median_days_to_close"] is None
    with pytest.raises(ValidationError):
        reports.funder_report(store, since="2026-03-01", until="2026-01-01", small_cell_threshold=5)


def test_funder_csv_preserves_suppression(clinic, tmp_path):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    close_with_outcome(clinic, matter)
    target = tmp_path / "funder.csv"
    result = reports.write_funder_csv(store, target, small_cell_threshold=5)
    assert result["path"] == str(target)
    text = target.read_text(encoding="utf-8")
    assert "section,key,count,suppressed" in text
    assert "intakes_by_issue,housing,,yes" in text
    assert "matters_closed_by_issue_and_outcome,housing:advice_only,,yes" in text
    assert "Sam Lee" not in text
    import os
    import stat

    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600


def test_outcome_and_interpreter_hours_reports(clinic):
    from conftest import make_person

    from casebridge import scheduling, sessions

    store = clinic["store"]
    person, intake, matter = make_matter(clinic, name="Hours Client", language="pt")
    close_with_outcome(clinic, matter, outcome="advice_only")
    outcomes = reports.outcome_report(store)
    assert outcomes["closed_total"] == 1
    assert outcomes["by_outcome"] == {"advice_only": 1}
    assert outcomes["by_issue"]["housing"]["advice_only"] == 1
    session = sessions.create_session(
        store,
        ACTOR,
        title="Clinic",
        starts_at="2026-02-02T09:00:00+00:00",
        ends_at="2026-02-02T12:00:00+00:00",
        capacity=5,
        max_session_hours=8,
        lead_staff_id=clinic["attorney"]["id"],
    )
    sessions.assign_interpreter(
        store, ACTOR, session["id"], interpreter_id=clinic["interpreter"]["id"], language="pt"
    )
    other = make_person(store, name="Appt Client", language="pt")
    from casebridge import intakes

    other_intake = intakes.add_intake(
        store,
        ACTOR,
        person_id=other["id"],
        issue_area="housing",
        summary="x",
        received_on="2026-01-05",
    )
    scheduling.book_appointment(
        store,
        ACTOR,
        person_id=other["id"],
        staff_id=clinic["supervisor"]["id"],
        starts_at="2026-02-03T10:00:00+00:00",
        ends_at="2026-02-03T11:30:00+00:00",
        purpose="Advice",
        max_appointment_hours=4,
        intake_id=other_intake["id"],
        interpreter_id=clinic["interpreter"]["id"],
    )
    hours = reports.interpreter_hours(store)
    assert hours[0]["session_hours"] == 3.0
    assert hours[0]["appointment_hours"] == 1.5
    assert hours[0]["total_hours"] == 4.5
    assert hours[0]["session_languages"] == ["pt"]
