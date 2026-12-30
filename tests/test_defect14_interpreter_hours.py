"""One interpreter covering two languages at one session works one hour.

The languages are listed beside the hours; they do not multiply them.
"""

from conftest import ACTOR

from casebridge import reports, sessions


def test_two_languages_same_session_count_one_hour(clinic):
    store = clinic["store"]
    session = sessions.create_session(
        store,
        ACTOR,
        title="Clinic",
        starts_at="2026-02-02T09:00:00+00:00",
        ends_at="2026-02-02T10:00:00+00:00",
        capacity=5,
        max_session_hours=8,
        lead_staff_id=clinic["attorney"]["id"],
    )
    for language in ("es", "pt"):
        sessions.assign_interpreter(
            store,
            ACTOR,
            session["id"],
            interpreter_id=clinic["interpreter"]["id"],
            language=language,
        )

    hours = reports.interpreter_hours(store)

    assert len(hours) == 1
    assert hours[0]["session_count"] == 1
    assert hours[0]["session_hours"] == 1.0
    assert hours[0]["total_hours"] == 1.0
    assert hours[0]["session_languages"] == ["es", "pt"]
