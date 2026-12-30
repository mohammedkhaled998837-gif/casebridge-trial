"""equipment_engine: one spec binds the seven lifecycle functions."""

from __future__ import annotations

import inspect

import pytest

from casebridge import equipment_engine
from casebridge.equipment_common import EquipmentSpec

SPEC = EquipmentSpec(
    singular="overhead-crane",
    plural="overhead-cranes",
    id_arg="crane_id",
    fields=(("rated_capacity_kg", 5000), ("max_rope_wear_pct", 10)),
    interval=182,
    metrics=(("load_test_kg", 5000), ("rope_wear_pct", 2)),
    flags=("brake", "limit_switch", "horn"),
    faulty=("horn_faulty", "horn failed its latest test"),
    functions=("add_crane", "decommission_crane", "list_overhead_cranes", "crane_report"),
    field_ranges=((100, 100000), (1, 50)),
    metric_ranges=((0, 200000), (0, 100)),
    judgements=(
        ("load_short", "rated_capacity_kg", True),
        ("rope_worn", "max_rope_wear_pct", False),
    ),
    available_key="available_capacity_kg",
    sound_parts="brake, limit switch, horn",
)


def test_bind_names_and_signatures() -> None:
    bound = equipment_engine.bind(SPEC)
    assert [fn.__name__ for fn in bound] == [
        "crane_detail",
        "add_crane",
        "record_test",
        "decommission_crane",
        "list_overhead_cranes",
        "list_tests",
        "crane_report",
    ]
    add_sig = inspect.signature(bound[1])
    assert add_sig.parameters["code"].kind is inspect.Parameter.KEYWORD_ONLY
    assert add_sig.parameters["rated_capacity_kg"].default == 5000
    assert add_sig.parameters["test_interval_days"].default == 182
    record_sig = inspect.signature(bound[2])
    assert record_sig.parameters["crane_id"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert record_sig.parameters["horn_ok"].default is True
    assert inspect.signature(bound[6]).parameters["due_within_days"].default == 30


def test_bind_rejects_spec_without_lifecycle_facts() -> None:
    bare = EquipmentSpec(
        singular="test-widget",
        plural="test-widgets",
        id_arg="widget_id",
        fields=(("capacity_kg", 100),),
        interval=182,
        metrics=(("load_kg", 90),),
        flags=("brake",),
        functions=("add_widget", "decommission_widget", "list_widgets", "widget_report"),
    )
    with pytest.raises(ValueError, match="no lifecycle facts"):
        equipment_engine.bind(bare)


def test_bound_kwargs_errors_match_handwritten() -> None:
    _detail, add, record, decommission, _list, list_tests, _report = equipment_engine.bind(SPEC)
    with pytest.raises(TypeError, match=r"add_crane\(\) got an unexpected keyword argument 'x'"):
        add(None, "actor", code="C-1", x=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"add_crane\(\) missing 1 required keyword-only"):
        add(None, "actor")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"record_test\(\) missing 2 required keyword-only"):
        record(None, "actor", 1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"decommission_crane\(\) missing 1 required"):
        decommission(None, "actor", 1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"list_tests\(\) missing 1 required"):
        list_tests(None)  # type: ignore[arg-type]


def test_within_judgements() -> None:
    row = {"rated_capacity_kg": 5000, "max_rope_wear_pct": 10}
    assert equipment_engine._within(SPEC, row, {"load_test_kg": 5000, "rope_wear_pct": 10})  # type: ignore[arg-type]
    assert not equipment_engine._within(SPEC, row, {"load_test_kg": 4999, "rope_wear_pct": 2})  # type: ignore[arg-type]
    assert not equipment_engine._within(SPEC, row, {"load_test_kg": 6000, "rope_wear_pct": 11})  # type: ignore[arg-type]


def test_later_equipment_specs_declare_lifecycle_facts() -> None:
    from casebridge.equipment_specs import EQUIPMENT_SPECS

    for _version, specs in EQUIPMENT_SPECS[7:]:
        assert len(specs) == 4
        for spec in specs:
            assert len(spec.field_ranges) == len(spec.fields)
            assert len(spec.metric_ranges) == len(spec.metrics) == 2
            assert len(spec.judgements) == 2
            assert spec.judgements[0][1] == spec.fields[-2][0]
            assert spec.judgements[1][1] == spec.fields[-1][0]
            assert spec.judgements[1][2] is False
            assert spec.available_key.startswith("available_")
            assert spec.sound_parts
            bound = equipment_engine.bind(spec)
            assert bound[1].__name__ == spec.functions[0]
            assert bound[6].__name__ == spec.functions[3]


def test_keyword_item_id_end_to_end(clinic) -> None:
    from casebridge import overhead_cranes
    from tests.conftest import ACTOR

    store, staff = clinic["store"], clinic["attorney"]["id"]
    crane = overhead_cranes.add_crane(store, ACTOR, code="OC-KW")
    result = overhead_cranes.record_test(
        store,
        ACTOR,
        crane_id=crane["id"],
        tested_by_staff_id=staff,
        outcome="pass",
        tested_on="2026-01-05",
    )
    assert result["status"] == "in_use"
    detail = overhead_cranes.crane_detail(store.conn, crane_id=crane["id"])
    assert detail["code"] == "OC-KW" and detail["tests"] == 1
    retired = overhead_cranes.decommission_crane(store, ACTOR, crane_id=crane["id"], note="done")
    assert retired["status"] == "decommissioned"


def test_item_id_binding_errors_name_the_real_parameter() -> None:
    detail, _add, record, decommission, _list, _lt, _report = equipment_engine.bind(SPEC)
    with pytest.raises(
        TypeError, match=r"record_test\(\) got multiple values for argument 'crane_id'"
    ):
        record(None, "actor", 1, crane_id=2, tested_by_staff_id=1, outcome="pass")  # type: ignore[arg-type]
    with pytest.raises(
        TypeError, match=r"decommission_crane\(\) got multiple values for argument 'crane_id'"
    ):
        decommission(None, "actor", 1, crane_id=2, note="x")  # type: ignore[arg-type]
    with pytest.raises(
        TypeError, match=r"crane_detail\(\) missing 1 required positional argument: 'crane_id'"
    ):
        detail(None)  # type: ignore[arg-type]
    with pytest.raises(
        TypeError, match=r"record_test\(\) missing 1 required positional argument: 'crane_id'"
    ):
        record(None, "actor", tested_by_staff_id=1, outcome="pass")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"record_test\(\) got an unexpected keyword argument 'x'"):
        record(None, "actor", x=1)  # type: ignore[arg-type]
    with pytest.raises(
        TypeError,
        match=r"missing 2 required keyword-only arguments: 'tested_by_staff_id' and 'outcome'",
    ):
        record(None, "actor", crane_id=1)  # type: ignore[arg-type]


def test_install_binds_spec_names_into_namespace() -> None:
    namespace: dict[str, object] = {}
    equipment_engine.install(namespace, SPEC)
    assert sorted(namespace) == [
        "add_crane",
        "crane_detail",
        "crane_report",
        "decommission_crane",
        "list_overhead_cranes",
        "list_tests",
        "record_test",
    ]
    bound = equipment_engine.bind(SPEC)
    for function in bound:
        installed = namespace[function.__name__]
        assert installed.__name__ == function.__name__  # type: ignore[attr-defined]
        assert inspect.signature(installed) == inspect.signature(function)  # type: ignore[arg-type]


def test_install_refuses_to_overwrite_existing_name() -> None:
    sentinel = object()
    namespace: dict[str, object] = {"decommission_crane": sentinel}
    with pytest.raises(ValueError, match="decommission_crane already defined"):
        equipment_engine.install(namespace, SPEC)
    assert namespace == {"decommission_crane": sentinel}


def test_declared_record_rules_and_sound_conditions() -> None:
    from casebridge.equipment_hooks import LifecycleHooks, run_pass_checks, sound_holds
    from casebridge.errors import ValidationError

    block = """
        flag:brake_ok !flag:leak | a pass requires brake sound and no leak
        load>=rated abs:drift<=5 | a pass requires load and drift within limits
        a+b<=10 a-b>=0 | a pass requires the pair within limits
        """
    row = {"rated": 100}  # type: ignore[dict-item]
    values = {"load": 100, "drift": -5, "a": 6, "b": 4}
    flags = {"brake_ok": True, "leak": False}
    run_pass_checks(block, row, values, flags)  # type: ignore[arg-type]
    assert sound_holds("flag:brake_ok load>=rated", row, values, flags)  # type: ignore[arg-type]
    assert not sound_holds("flag:brake_ok load>rated", row, values, flags)  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="brake sound"):
        run_pass_checks(block, row, values, {**flags, "leak": True})  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="load and drift"):
        run_pass_checks(block, row, {**values, "drift": 6}, flags)  # type: ignore[arg-type]
    # Pre-record checks have no register row: row bounds refuse.
    with pytest.raises(ValueError, match="invalid declared condition"):
        LifecycleHooks(pre_rules="load>=rated | a pass requires load")
    LifecycleHooks(pre_rules="load>=100 | a pass requires load")
    for bad in ("flag: | x", "load>>1 | x", "load>= | x", "load>=1", "load>=1 | "):
        with pytest.raises(ValueError, match="invalid declared"):
            LifecycleHooks(record_rules=bad)
    with pytest.raises(ValueError, match="mutually exclusive"):
        LifecycleHooks(record_rules="load>=1 | x", record_checks=lambda *args: None)
    with pytest.raises(ValueError, match="sound_rules excludes"):
        LifecycleHooks(sound_rules="flag:brake_ok", sound=lambda *args: True)
