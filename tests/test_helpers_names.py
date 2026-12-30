"""Singular table names for not-found messages derive, with exceptions."""

from __future__ import annotations

import pytest

from casebridge.errors import ValidationError
from casebridge.helpers import _singular_name
from casebridge.row_writes import _name_exceptions


def test_derived_singular_names() -> None:
    assert _singular_name("waitlist_entries") == "waitlist entry"
    assert _singular_name("partners") == "partner"
    assert _singular_name("destruction_batches") == "destruction batch"
    assert _singular_name("archive_boxes") == "archive box"
    assert _singular_name("feedback_responses") == "feedback response"
    assert _singular_name("appraisal_cycles") == "appraisal cycle"


def test_exception_singular_names() -> None:
    assert _singular_name("qa_reviews") == "QA review"
    assert _singular_name("kpis") == "KPI"
    assert _singular_name("checklist_template_items") == "template item"
    assert _singular_name("sewage_pumps") == "sewage pumping station"
    assert _singular_name("first_aid_equipment") == "first-aid equipment item"


def test_name_exceptions_spec_refuses_malformed() -> None:
    assert _name_exceptions("qa_reviews=QA review;kpis=KPI") == {
        "qa_reviews": "QA review",
        "kpis": "KPI",
    }
    for bad in (
        "qa_reviews",
        "qa_reviews=",
        "=QA review",
        "qa-reviews=QA review",
        "kpis=KPI;kpis=key indicator",
    ):
        with pytest.raises(ValidationError):
            _name_exceptions(bad)
