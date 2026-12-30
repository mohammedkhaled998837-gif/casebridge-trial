"""Future-dated matter deadline/document steps are refused by name.

Hand calculation: a matter opened in the past has 4 needed documents
and one filing deadline due in 10 days, still pending today.
Resolving that deadline, receiving a document, or correcting a
received date 17 days ahead (money-seven case 3) must record
nothing: the deadline stays pending with no completed_on, every
document stays needed with no received_on. The same steps today
record once: deadline done today, first document received today,
and its correction to yesterday sticks. A future due_on stays a
legitimate plan.
"""

from datetime import date, timedelta

import pytest
from conftest import ACTOR, make_matter

from casebridge import matters
from casebridge.errors import ValidationError


def test_future_deadline_and_document_steps_refused_by_name(clinic):
    store = clinic["store"]
    _, _, matter = make_matter(clinic)
    today = date.today()
    future = (today + timedelta(days=17)).isoformat()
    deadline = matters.add_deadline(
        store,
        ACTOR,
        matter_id=matter["id"],
        title="File response",
        kind="filing",
        due_on=(today + timedelta(days=10)).isoformat(),
    )
    doc = matter["documents"][0]

    with pytest.raises(ValidationError, match="on cannot be in the future"):
        matters.resolve_deadline(store, ACTOR, deadline["id"], outcome="done", on=future)
    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        matters.receive_document(store, ACTOR, doc["id"], received_on=future)

    deadlines = matters.list_deadlines(store, matter_id=matter["id"])
    assert [(d["status"], d["completed_on"]) for d in deadlines] == [("pending", None)]
    documents = matters.list_documents(store, matter_id=matter["id"])
    assert [(d["status"], d["received_on"]) for d in documents] == [("needed", None)] * 4

    received = matters.receive_document(store, ACTOR, doc["id"], received_on=today.isoformat())
    assert (received["status"], received["received_on"]) == ("received", today.isoformat())
    with pytest.raises(ValidationError, match="received_on cannot be in the future"):
        matters.correct_document(store, ACTOR, doc["id"], action="correct", received_on=future)
    yesterday = (today - timedelta(days=1)).isoformat()
    corrected = matters.correct_document(
        store, ACTOR, doc["id"], action="correct", received_on=yesterday
    )
    assert corrected["received_on"] == yesterday

    resolved = matters.resolve_deadline(
        store, ACTOR, deadline["id"], outcome="done", on=today.isoformat()
    )
    assert (resolved["status"], resolved["completed_on"]) == ("done", today.isoformat())
