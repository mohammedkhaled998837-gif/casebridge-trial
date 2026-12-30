"""listing.detail_list: declared filters, validation order, day handling."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from casebridge import absence, access_equipment, air_quality, checklists, intakes
from casebridge.errors import NotFoundError, ValidationError
from casebridge.listing import (
    detail_list,
    detail_lister,
    detail_maker,
    report_maker,
    retire_maker,
    row_list,
    row_lister,
)
from tests.conftest import ACTOR


def _detail(conn: Any, row_id: int, *, as_of: date | None = None) -> dict[str, Any]:
    return {"id": row_id, "as_of": as_of.isoformat() if as_of else None}


def test_detail_list_filters_and_day(store: Any) -> None:
    access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    access_equipment.add_equipment(store, ACTOR, code="TOW-1", kind="tower")
    rows = detail_list(
        store,
        "access_equipment|code, id",
        _detail,
        (("choice", "kind", "tower", access_equipment.KINDS), ("day", "2026-12-27")),
    )
    assert rows == [{"id": 2, "as_of": "2026-12-27"}]
    unfiltered = detail_list(store, "access_equipment|code, id", _detail)
    assert [row["id"] for row in unfiltered] == [1, 2]
    assert unfiltered[0]["as_of"] is None


def test_detail_list_validation_precedence(store: Any) -> None:
    # Choice validation runs before the day parse when declared first.
    with pytest.raises(ValidationError, match="status must be one of"):
        access_equipment.list_equipment(store, status="bogus", as_of="not-a-date")
    with pytest.raises(ValidationError, match="as_of must be an ISO date"):
        access_equipment.list_equipment(store, status="in_service", as_of="not-a-date")
    # Absence lists parse the day before checking the parent staff row.
    with pytest.raises(ValidationError, match="as_of must be an ISO date"):
        absence.list_absences(store, staff_id=999, as_of="not-a-date")
    with pytest.raises(NotFoundError):
        absence.list_absences(store, staff_id=999, status="bogus")
    with pytest.raises(ValidationError, match="status must be one of"):
        air_quality.list_monitors(store, status="bogus")
    with pytest.raises(ValidationError, match="issue_area must be one of"):
        checklists.list_templates(store, issue_area="bogus")


def test_row_list_parent_and_eq_filters(store: Any) -> None:
    staff = intakes.add_staff(
        store, ACTOR, name="Ana Ruiz", role="attorney", languages="en", capacity=20
    )
    first = access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    second = access_equipment.add_equipment(store, ACTOR, code="TOW-1", kind="tower")
    for equipment in (first, second):
        access_equipment.record_inspection(
            store,
            ACTOR,
            int(equipment["id"]),
            inspected_by_staff_id=int(staff["id"]),
            outcome="pass",
            inspected_on="2026-01-02",
        )
    rows = access_equipment.list_inspections(store, equipment_id=int(first["id"]))
    assert [row["equipment_id"] for row in rows] == [first["id"]]
    direct = row_list(
        store,
        "access_inspections|id",
        "id, equipment_id",
        (("parent_only", "access_equipment", int(second["id"])),),
    )
    assert len(direct) == 2
    with pytest.raises(NotFoundError):
        access_equipment.list_inspections(store, equipment_id=999)


def test_detail_list_unknown_filter_refuses(store: Any) -> None:
    with pytest.raises(ValueError, match="unknown list filter"):
        detail_list(store, "staff|id", _detail, (("bogus", "id", 1),))
    for spec in ("staff", "staff|", "|id", "staff|id;drop", "staff|id|x"):
        with pytest.raises(ValueError, match="invalid list spec"):
            detail_list(store, spec, _detail)


def test_declared_lister_restores_signature_and_filters(store: Any) -> None:
    import inspect

    list_equipment = detail_lister(
        "access_equipment|code, id|kind:str? as_of:object",
        _detail,
        (("choice", "kind", "kind", access_equipment.KINDS), ("day", "as_of")),
    )
    signature = inspect.signature(list_equipment)
    assert list(signature.parameters) == ["store", "kind", "as_of"]
    assert signature.parameters["kind"].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters["kind"].annotation == "str | None"
    assert signature.parameters["kind"].default is None
    assert signature.return_annotation == "list[dict[str, Any]]"
    access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    assert list_equipment(store, kind="ladder", as_of="2026-12-27") == [
        {"id": 1, "as_of": "2026-12-27"}
    ]
    with pytest.raises(TypeError):
        list_equipment(store, "ladder")


def test_declared_row_lister_required_positional_and_negation(clinic: Any) -> None:
    store = clinic["store"]
    import inspect

    list_inspections = row_lister(
        "access_inspections|id|+equipment_id:int! include_passes:bool=False",
        "id, equipment_id, outcome",
        (
            ("parent_only", "access_equipment", "equipment_id"),
            ("eq", "equipment_id", "equipment_id"),
            ("unless", "outcome = 'fail'", "include_passes"),
        ),
    )
    signature = inspect.signature(list_inspections)
    assert signature.parameters["equipment_id"].default is inspect.Parameter.empty
    assert signature.parameters["equipment_id"].annotation == "int"
    assert signature.parameters["include_passes"].default is False
    equipment = access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    staff = clinic["attorney"]
    access_equipment.record_inspection(
        store,
        ACTOR,
        int(equipment["id"]),
        inspected_by_staff_id=int(staff["id"]),
        outcome="fail",
        defect_detail="bent rung",
    )
    rows = list_inspections(store, int(equipment["id"]), include_passes=True)
    assert [row["outcome"] for row in rows] == ["fail"]
    assert list_inspections(store, equipment_id=int(equipment["id"])) == rows


def test_declared_lister_rejects_bad_declarations(store: Any) -> None:
    with pytest.raises(ValueError, match="bad lister param"):
        row_lister("staff|id|status:bogus?", "id")
    with pytest.raises(ValueError, match="unknown parameter"):
        row_lister("staff|id|", "id", (("eq", "id", "missing"),))
    with pytest.raises(ValueError, match="unknown lister filter"):
        row_lister("staff|id|x:int?", "id", (("bogus", "id", "x"),))
    for spec in (
        "staff",
        "staff|id",
        "staff|id|x:int?|extra",
        "staff;drop|id|",
        "staff||",
        "|id|",
        "staff|id;drop|",
    ):
        with pytest.raises(ValueError, match="invalid lister spec"):
            row_lister(spec, "id")


def test_declared_lister_negated_filter_reference(clinic: Any) -> None:
    store = clinic["store"]
    list_staff = row_lister(
        "staff|id|active_only:bool=True",
        "id, name, active",
        (("unless", "active = 1", "not:active_only"),),
    )
    assert [row["name"] for row in list_staff(store)] == ["Ana Ruiz", "Sue Park"]
    assert len(list_staff(store, active_only=False)) == 2


def test_detail_maker_restores_signature_and_derives_flags(store: Any) -> None:
    import inspect

    def _equipment_flags(conn: Any, row: dict[str, Any], day: date, equipment_id: int) -> None:
        row["flagged"] = (equipment_id, day.isoformat())

    equipment_detail = detail_maker("access_equipment", _equipment_flags, id_name="equipment_id")
    signature = inspect.signature(equipment_detail)
    assert equipment_detail.__name__ == "equipment_detail"
    assert list(signature.parameters) == ["conn", "equipment_id", "as_of"]
    assert signature.parameters["as_of"].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters["as_of"].annotation == "date | None"
    assert signature.return_annotation == "dict[str, Any]"
    access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    row = equipment_detail(store.conn, 1, as_of=date(2026, 12, 27))
    assert row["flagged"] == (1, "2026-12-27")
    with pytest.raises(NotFoundError):
        equipment_detail(store.conn, 999)
    with pytest.raises(ValueError, match="bad detail declaration"):
        detail_maker("access_equipment", _detail, id_name="equipment_id")


def test_report_maker_restores_signature_and_parses_day(store: Any) -> None:
    import inspect

    def _sample_report_body(store: Any, day: date) -> dict[str, Any]:
        return {"as_of": day.isoformat()}

    sample_report = report_maker(_sample_report_body)
    signature = inspect.signature(sample_report)
    assert sample_report.__name__ == "sample_report"
    assert list(signature.parameters) == ["store", "as_of"]
    assert signature.parameters["as_of"].annotation == "object"
    assert sample_report(store, as_of="2026-12-27") == {"as_of": "2026-12-27"}
    assert sample_report(store) == {"as_of": date.today().isoformat()}
    with pytest.raises(ValidationError, match="as_of must be an ISO date"):
        sample_report(store, as_of="not-a-date")
    with pytest.raises(ValueError, match="bad report declaration"):
        report_maker(_detail)


def test_retire_maker_guard_audit_and_signature(store: Any) -> None:
    import inspect

    from casebridge.errors import StateError

    def _equipment_flags(conn: Any, row: dict[str, Any], day: date, equipment_id: int) -> None:
        row["seen"] = True

    detail = detail_maker("access_equipment", _equipment_flags, id_name="equipment_id")
    retire_equipment = retire_maker(
        "access_equipment",
        detail,
        "equipment {} already retired",
        "access_equipment.retire",
        name="retire_equipment",
        id_name="equipment_id",
    )
    signature = inspect.signature(retire_equipment)
    assert retire_equipment.__name__ == "retire_equipment"
    assert retire_equipment.__qualname__ == "retire_equipment"
    assert detail.__qualname__ == "equipment_detail"
    assert list(signature.parameters) == ["store", "actor", "equipment_id", "note"]
    assert signature.parameters["note"].kind is inspect.Parameter.KEYWORD_ONLY
    access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    with pytest.raises(ValidationError, match="note"):
        retire_equipment(store, ACTOR, 1, note="")
    row = retire_equipment(store, ACTOR, 1, note="worn out")
    assert row["status"] == "retired"
    assert row["seen"] is True
    with pytest.raises(StateError, match="equipment 1 already retired"):
        retire_equipment(store, ACTOR, 1, note="again")
    with pytest.raises(ValueError, match="bad retire declaration"):
        retire_maker(
            "access_equipment",
            detail,
            "no placeholder",
            "access_equipment.retire",
            name="retire_equipment",
            id_name="equipment_id",
        )


def test_declared_string_filters_match_tuple_form(store: Any) -> None:
    access_equipment.add_equipment(store, ACTOR, code="LAD-1", kind="ladder")
    access_equipment.add_equipment(store, ACTOR, code="TOW-1", kind="tower")
    list_equipment = detail_lister(
        "access_equipment|code, id|kind:str? as_of:object",
        _detail,
        ("choice:kind;day", access_equipment.KINDS),
    )
    assert list_equipment(store, kind="ladder", as_of="2026-12-27") == [
        {"id": 1, "as_of": "2026-12-27"}
    ]
    with pytest.raises(ValidationError, match="kind must be one of"):
        list_equipment(store, kind="bogus")
    list_inspections = row_lister(
        "access_inspections|id|+equipment_id:int! include_passes:bool=False",
        "id, equipment_id, outcome",
        "parent_only:access_equipment:equipment_id;eq:equipment_id;"
        "unless:include_passes:outcome = 'fail'",
    )
    equipment = access_equipment.add_equipment(store, ACTOR, code="GEN-1", kind="platform")
    staff = intakes.add_staff(
        store, ACTOR, name="Ana Ruiz", role="attorney", languages="en", capacity=20
    )
    access_equipment.record_inspection(
        store,
        ACTOR,
        int(equipment["id"]),
        inspected_by_staff_id=int(staff["id"]),
        outcome="fail",
        defect_detail="bent rung",
    )
    assert [row["outcome"] for row in list_inspections(store, int(equipment["id"]))] == ["fail"]
    with pytest.raises(NotFoundError):
        list_inspections(store, 999)


def test_declared_string_filters_refuse_bad_declarations() -> None:
    for filters, params in [
        ("bogus:status", "status:str?"),
        ("choice:status", "status:str?"),
        (("choice:status", ("a",), ("b",)), "status:str?"),
        (("choice:status", "not-a-tuple"), "status:str?"),
        ("eq:status:missing", "status:str?"),
        ("unless:include_inactive", "include_inactive:bool=False"),
        ("parent:box_id", "box_id:int?"),
        ("day:as_of:extra", "as_of:object"),
        ("choice:status;;day", "status:str? as_of:object"),
    ]:
        with pytest.raises(ValueError, match="lister filter|unknown parameter"):
            row_lister(f"staff|id|{params}", "id", filters)  # type: ignore[arg-type]
