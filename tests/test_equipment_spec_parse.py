"""equipment_spec_parse: declaration-block facts and strict refusals."""

from __future__ import annotations

from casebridge.equipment_common import EquipmentSpec


def test_parse_specs_block_facts_and_derivations() -> None:
    from casebridge.equipment_common import parse_specs

    (spec,) = parse_specs(
        """
        overhead-crane id=crane_id interval=365 count_tests add_or
          fields rated_capacity_kg=5000[100..100000]
            max_rope_wear_pct=10[1..50]
          metrics load_test_kg=5000[0..200000] rope_wear_pct=2[0..100]
          flags brake limit_switch horn
          judgements load_short<rated_capacity_kg rope_worn>max_rope_wear_pct
          available available_capacity_kg
          functions add_crane decommission_crane list_overhead_cranes crane_report
          schema test_interval_days=182
          sound brake, limit_switch, horn
        """
    )
    assert spec == EquipmentSpec(
        singular="overhead-crane",
        id_arg="crane_id",
        fields=(("rated_capacity_kg", 5000), ("max_rope_wear_pct", 10)),
        interval=365,
        metrics=(("load_test_kg", 5000), ("rope_wear_pct", 2)),
        flags=("brake", "limit_switch", "horn"),
        functions=("add_crane", "decommission_crane", "list_overhead_cranes", "crane_report"),
        count_tests=True,
        add_or=True,
        schema_overrides=(("test_interval_days", 182),),
        field_ranges=((100, 100000), (1, 50)),
        metric_ranges=((0, 200000), (0, 100)),
        judgements=(
            ("load_short", "rated_capacity_kg", True),
            ("rope_worn", "max_rope_wear_pct", False),
        ),
        available_key="available_capacity_kg",
        sound_parts="brake, limit_switch, horn",
    )


def test_parse_specs_refuses_malformed() -> None:
    import pytest

    from casebridge.equipment_common import parse_specs

    good = (
        "thing count_tests\n"
        "  fields capacity=1[0..9]\n"
        "  metrics load=1[0..9]\n"
        "  flags brake\n"
        "  judgements load_short<capacity\n"
        "  available available_capacity\n"
    )
    assert parse_specs(good)[0].singular == "thing"
    for block in (
        "",
        "Thing\n  fields capacity=1[0..9]\n",
        good.replace("count_tests", "bogus"),
        good.replace("capacity=1[0..9]", "capacity=1[9..0]"),
        good.replace("capacity=1[0..9]", "capacity=1"),
        good.replace("load_short<capacity", "load_short<missing"),
        good.replace("  flags brake\n", ""),
        good + good,
        good.replace("  flags brake", "  flags brake\n  flags horn"),
    ):
        with pytest.raises(ValueError):
            parse_specs(block)


def test_parse_specs_refuses_duplicates_and_out_of_range() -> None:
    import pytest

    from casebridge.equipment_common import parse_specs

    good = (
        "thing id=thing_id interval=90\n"
        "  fields capacity=1[0..9]\n"
        "  metrics load=1[0..9]\n"
        "  flags brake horn\n"
        "  judgements load_short<capacity\n"
        "  available available_capacity\n"
    )
    assert parse_specs(good)[0].singular == "thing"
    for block in (
        good.replace("id=thing_id", "id=thing_id id=other_id"),
        good.replace("interval=90", "interval=90 interval=30"),
        good.replace("flags brake horn", "flags brake brake"),
        good.replace("capacity=1[0..9]", "capacity=99[0..9]"),
        good + "  schema bogus_field=10\n",
        good.replace(
            "  available available_capacity\n",
            "  available available_capacity\n"
            "  functions add_thing add_thing list_things thing_report\n",
        ),
    ):
        with pytest.raises(ValueError):
            parse_specs(block)


def test_parse_specs_bespoke_block_facts() -> None:
    from casebridge.equipment_common import parse_specs

    (spec,) = parse_specs(
        """
        fridge interval=0 verb=log noun=log !count_overdue
          label {kind}
          fields target_max_c_x10=50[-300..150]
          metrics temp_c_x10=40[-400..400] expected=0[1..9]!
          text kind=fridge:fridge,freezer
          flag_specs stock_discarded alarm_untested>alarm_tested
          statuses in_use quarantined retired
          help register a fridge
          help record a log
          help retire a fridge
          help list fridges
          help list logs
          help quarantined fridges
          bucket quarantined high quarantined after warm logs
          count_extra fridge_warm SELECT COUNT(*) FROM fridges
        """
    )
    assert spec.interval == 0
    assert spec.label_override == "{kind}"
    assert spec.count_overdue is False
    assert spec.text_fields == (("kind", "fridge"),)
    assert spec.text_choices == (("kind", ("fridge", "freezer")),)
    assert spec.flag_specs == (
        ("stock_discarded", "stock_discarded", False),
        ("alarm_untested", "alarm_tested", True),
    )
    assert spec.metric_ranges == ((-400, 400), (1, 9))
    assert len(spec.helps) == 6
    assert spec.buckets == (("quarantined", "high", "quarantined after warm logs"),)
    assert spec.count_extra == (("fridge_warm", "SELECT COUNT(*) FROM fridges"),)


def test_parse_specs_bespoke_refuses_malformed() -> None:
    import pytest

    from casebridge.equipment_common import parse_specs

    good = (
        "thing verb=check !count_overdue\n"
        "  flag_specs alarm_untested>alarm_tested\n"
        + "".join(f"  help help {index}\n" for index in range(6))
        + "  bucket fault high is at fault\n"
    )
    assert parse_specs(good)[0].singular == "thing"
    for block in (
        good.replace("verb=check", "verb=check verb=log"),
        good.replace("!count_overdue", "!verb"),
        good.replace("alarm_untested>alarm_tested", "alarm_untested>alarm_tested alarm_untested"),
        good.replace("  help help 5\n", ""),
        good.replace("bucket fault high", "bucket fault urgent"),
        good + "  bucket fault low duplicate key\n",
        good.replace("  bucket", "  text kind=fridge:freezer\n  bucket"),
        good.replace("  bucket", "  count_extra key DELETE FROM things\n  bucket"),
        good.replace("  bucket", "  metrics expected=0[1..9]\n  bucket"),
        good.replace("  bucket", "  metrics expected=5[1..9]!\n  bucket"),
    ):
        with pytest.raises(ValueError):
            parse_specs(block)


def test_parse_specs_refuses_header_section_duplicates() -> None:
    import pytest

    from casebridge.equipment_common import parse_specs

    good = (
        "thing verb=check\n"
        + "".join(f"  help help {index}\n" for index in range(6))
        + "  bucket fault high is at fault\n"
    )
    for block in (
        good.replace("verb=check", "verb=check label_override=alpha") + "  label beta gamma\n",
        good.replace("verb=check", "verb=check available_key=alpha")
        + "  available available_capacity\n",
        good.replace("verb=check", "verb=check sound_parts=alpha") + "  sound beta\n",
        good.replace("verb=check", "verb=check lifecycle_label=alpha") + "  lifecycle_label beta\n",
        good + "  commands only-one\n",
        good + "  register_order text bogus\n",
        good.replace("verb=check", "verb=check interval_range=-5..10"),
        good.replace("verb=check", "verb=check report_due_default=-5"),
    ):
        with pytest.raises(ValueError):
            parse_specs(block)


def test_parse_specs_plain_count_extra_is_tuple() -> None:
    from casebridge.equipment_common import parse_specs

    (spec,) = parse_specs(
        "thing\n"
        "  fields capacity=1[0..9]\n"
        "  metrics load=1[0..9]\n"
        "  flags brake\n"
        "  judgements load_short<capacity\n"
        "  available available_capacity\n"
        "  count_extra thing_count SELECT COUNT(*) FROM things\n"
    )
    assert spec.count_extra == (("thing_count", "SELECT COUNT(*) FROM things"),)
