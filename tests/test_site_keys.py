"""Site keys: issue/return/lost flow, overdue, audit reconciliation."""

import pytest

from casebridge import premises, site_keys
from casebridge.errors import RuleError, StateError, ValidationError
from tests.conftest import ACTOR


@pytest.fixture()
def keys(clinic):
    store = clinic["store"]
    site = premises.add_premises(store, ACTOR, name="Main office")
    front = site_keys.add_key(store, ACTOR, code="k1", label="Front door", premises_id=site["id"])
    cabinet = site_keys.add_key(
        store, ACTOR, code="K2", label="Records cabinet", kind="key", premises_id=site["id"]
    )
    fob = site_keys.add_key(store, ACTOR, code="F1", label="Alarm fob", kind="fob")
    return {**clinic, "site": site, "front": front, "cabinet": cabinet, "fob": fob}


def test_issue_return_cycle(keys):
    store = keys["store"]
    issued = site_keys.issue_key(
        store,
        ACTOR,
        key_id=keys["front"]["id"],
        staff_id=keys["attorney"]["id"],
        issued_on="2026-12-01",
        due_back_on="2026-12-08",
    )
    assert issued["status"] == "issued" and issued["holder_name"] == "Ana Ruiz"
    with pytest.raises(StateError, match="only available"):
        site_keys.issue_key(
            store, ACTOR, key_id=keys["front"]["id"], staff_id=keys["supervisor"]["id"]
        )
    returned = site_keys.return_key(
        store, ACTOR, key_id=keys["front"]["id"], returned_on="2026-12-05"
    )
    assert returned["status"] == "available" and returned["holder_name"] is None
    assert returned["issues"][0]["return_condition"] == "good"
    with pytest.raises(StateError, match="not currently issued"):
        site_keys.return_key(store, ACTOR, key_id=keys["front"]["id"])


def test_overdue_and_report(keys):
    store = keys["store"]
    site_keys.issue_key(
        store,
        ACTOR,
        key_id=keys["cabinet"]["id"],
        staff_id=keys["attorney"]["id"],
        issued_on="2026-11-01",
        due_back_on="2026-11-15",
    )
    report = site_keys.keys_report(store, as_of="2026-12-25")
    assert report["totals"] == {
        "keys": 3,
        "available": 2,
        "issued": 1,
        "lost": 0,
        "retired": 0,
        "overdue": 1,
        "inactive_holders": 0,
    }
    assert report["holders"][0]["staff_name"] == "Ana Ruiz"
    assert report["overdue"][0]["code"] == "K2"


def test_lost_found_retire(keys):
    store = keys["store"]
    site_keys.issue_key(
        store,
        ACTOR,
        key_id=keys["fob"]["id"],
        staff_id=keys["attorney"]["id"],
        issued_on="2026-12-01",
    )
    lost = site_keys.report_lost(
        store, ACTOR, key_id=keys["fob"]["id"], on="2026-12-03", note="left on bus"
    )
    assert lost["status"] == "lost"
    assert lost["issues"][0]["status"] == "lost"
    found = site_keys.found_key(store, ACTOR, key_id=keys["fob"]["id"], note="bus depot")
    assert found["status"] == "available"
    retired = site_keys.retire_key(
        store, ACTOR, key_id=keys["fob"]["id"], note="replaced by card readers"
    )
    assert retired["status"] == "retired"
    with pytest.raises(StateError, match="already retired"):
        site_keys.retire_key(store, ACTOR, key_id=keys["fob"]["id"], note="again")


def test_damaged_return_needs_note_and_duplicate_code(keys):
    store = keys["store"]
    with pytest.raises(RuleError, match="already exists"):
        site_keys.add_key(store, ACTOR, code="k1", label="Duplicate")
    site_keys.issue_key(
        store,
        ACTOR,
        key_id=keys["front"]["id"],
        staff_id=keys["attorney"]["id"],
        issued_on="2026-12-01",
    )
    with pytest.raises(ValidationError, match="damaged return"):
        site_keys.return_key(
            store, ACTOR, key_id=keys["front"]["id"], returned_on="2026-12-02", condition="damaged"
        )
    damaged = site_keys.return_key(
        store,
        ACTOR,
        key_id=keys["front"]["id"],
        returned_on="2026-12-02",
        condition="damaged",
        note="bent in lock",
    )
    assert damaged["issues"][0]["return_condition"] == "damaged"


def test_key_audit_reconciliation(keys):
    store = keys["store"]
    site_keys.issue_key(
        store,
        ACTOR,
        key_id=keys["cabinet"]["id"],
        staff_id=keys["attorney"]["id"],
        issued_on="2026-12-01",
    )
    clean = site_keys.key_audit(store, counted_codes=["K1", "F1"])
    assert clean["clean"] is True
    messy = site_keys.key_audit(store, counted_codes=["K1", "K2", "ZZ9"])
    assert messy["clean"] is False
    assert [m["code"] for m in messy["missing_from_cabinet"]] == ["F1"]
    assert messy["unknown_codes"] == ["ZZ9"]
    assert messy["status_mismatch"][0]["code"] == "K2"
    assert messy["status_mismatch"][0]["holder_name"] == "Ana Ruiz"
