"""audit_tail: audit entry written before the row/detail return."""

from __future__ import annotations

from typing import Any

from casebridge import intakes
from casebridge.audit_tail import audit_row, audited
from tests.conftest import ACTOR


def _audit_rows(store: Any) -> list[dict[str, Any]]:
    rows = store.conn.execute(
        "SELECT actor, action, entity, entity_id, detail FROM audit_log ORDER BY id"
    ).fetchall()
    return [dict(row) for row in rows]


def test_audit_row_writes_entry_and_returns_stored_row(store: Any) -> None:
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210_000,
    )
    before = len(_audit_rows(store))
    with store.write() as conn:
        row = audit_row(conn, ACTOR, "persons.checked", "persons", person["id"], "seen")
    assert row["id"] == person["id"]
    assert row["full_name"] == "Sam Lee"
    entries = _audit_rows(store)[before:]
    assert entries == [
        {
            "actor": ACTOR,
            "action": "persons.checked",
            "entity": "persons",
            "entity_id": person["id"],
            "detail": "seen",
        }
    ]


def test_audit_row_accepts_object_typed_id_and_validates_via_fetch(store: Any) -> None:
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210_000,
    )
    person_id: object = person["id"]
    with store.write() as conn:
        row = audit_row(conn, ACTOR, "persons.checked", "persons", person_id)
    assert row["id"] == person["id"]
    assert _audit_rows(store)[-1]["entity_id"] == person["id"]
    assert _audit_rows(store)[-1]["detail"] == ""
    # An invalid id raises get_row's ValidationError and the write
    # transaction rolls the audit entry back with it.
    import pytest

    from casebridge.errors import ValidationError

    before = len(_audit_rows(store))
    with pytest.raises(ValidationError), store.write() as conn:
        audit_row(conn, ACTOR, "persons.checked", "persons", "not-an-id")
    assert len(_audit_rows(store)) == before


def test_audited_writes_entry_and_returns_domain_detail(store: Any) -> None:
    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210_000,
    )
    seen: list[int] = []

    def detail(conn: Any, person_id: int) -> dict[str, Any]:
        seen.append(len(_audit_rows(store)))
        return {"id": person_id, "custom": True}

    before = len(_audit_rows(store))
    with store.write() as conn:
        row = audited(conn, ACTOR, "persons.reviewed", "persons", person["id"], detail)
    assert row == {"id": person["id"], "custom": True}
    # The audit entry exists before the detail callable runs.
    assert seen == [before + 1]
    assert _audit_rows(store)[-1]["detail"] == ""


def test_audited_forwards_as_of_to_domain_detail(store: Any) -> None:
    from datetime import date

    person = intakes.add_person(
        store,
        ACTOR,
        full_name="Sam Lee",
        language="en",
        household_size=3,
        monthly_income_cents=210_000,
    )
    seen: list[Any] = []

    def detail(conn: Any, person_id: int, *, as_of: Any = None) -> dict[str, Any]:
        seen.append((len(_audit_rows(store)), as_of))
        return {"id": person_id, "as_of": as_of}

    before = len(_audit_rows(store))
    day = date(2026, 2, 3)
    with store.write() as conn:
        row = audited(
            conn,
            ACTOR,
            "persons.reviewed",
            "persons",
            person["id"] + 100,
            detail,
            "seen",
            as_of=day,
            detail_id=person["id"],
        )
    assert row == {"id": person["id"], "as_of": day}
    # The audit entry exists before the detail callable runs.
    assert seen == [(before + 1, day)]
    assert _audit_rows(store)[-1]["detail"] == "seen"
    # The audit entry keeps the child id; the detail got the parent id.
    assert _audit_rows(store)[-1]["entity_id"] == person["id"] + 100
