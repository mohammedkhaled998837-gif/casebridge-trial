"""Future-dated maintenance job report refused by name.

Hand calculation: one premises at 120000 cents a month and no jobs
means today's facilities report has zero open jobs. A job reported
17 days ahead must record nothing, so the report still shows zero
open jobs and the same 120000 monthly cost. The same job reported
today with a due date two days ahead records once: one open job,
not overdue today, estimate 5000.
"""

from datetime import date, timedelta

import pytest

from casebridge import premises
from casebridge.errors import ValidationError
from tests.conftest import ACTOR


def test_future_job_report_refused_by_name(store):
    today = date.today()
    site = premises.add_premises(store, ACTOR, name="Main office", monthly_cost_cents=120_000)
    future = today + timedelta(days=17)
    with pytest.raises(ValidationError, match="reported_on cannot be in the future"):
        premises.report_job(
            store,
            ACTOR,
            premises_id=site["id"],
            title="Leaking tap",
            priority="urgent",
            reported_on=future.isoformat(),
            due_on=(future + timedelta(days=2)).isoformat(),
            estimated_cents=5_000,
        )
    report = premises.facilities_report(store)
    assert report["open_jobs"] == []
    assert report["overdue_jobs"] == []
    assert report["monthly_cost_cents"] == 120_000
    job = premises.report_job(
        store,
        ACTOR,
        premises_id=site["id"],
        title="Leaking tap",
        priority="urgent",
        reported_on=today.isoformat(),
        due_on=(today + timedelta(days=2)).isoformat(),
        estimated_cents=5_000,
    )
    assert job["reported_on"] == today.isoformat()
    report = premises.facilities_report(store)
    assert len(report["open_jobs"]) == 1
    assert report["open_jobs"][0]["estimated_cents"] == 5_000
    assert report["overdue_jobs"] == []
