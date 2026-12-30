import pytest

from casebridge.declared import schema_map, split_map, tuple_map


def test_tuple_map_rows_and_continuation():
    assert tuple_map("a: One | Two\nb: Three |\n  Four") == {
        "a": ("One", "Two"),
        "b": ("Three", "Four"),
    }


def test_split_map_rows():
    assert split_map("a: x y_1 18_24\nb: z") == {"a": ("x", "y_1", "18_24"), "b": ("z",)}


def test_schema_map_rows():
    assert schema_map("a: req_one req_two | opt_one\nb: req |") == {
        "a": (("req_one", "req_two"), ("opt_one",)),
        "b": (("req",), ()),
    }


@pytest.mark.parametrize(
    "parser,block",
    [
        (tuple_map, "a One | Two"),
        (tuple_map, "a: One | One"),
        (tuple_map, "a: One |\na: Two"),
        (split_map, "a: x x"),
        (split_map, "a: x-y"),
        (schema_map, "a: req opt"),
        (schema_map, "a: | opt"),
        (schema_map, "a: req | req"),
        (tuple_map, ""),
    ],
)
def test_declared_parsers_refuse_malformed(parser, block):
    with pytest.raises(ValueError, match="declared|malformed|duplicate"):
        parser(block)


def test_label_map_rows():
    from casebridge.declared import label_map

    assert label_map("a: First label\nb: Second") == {"a": "First label", "b": "Second"}


def test_label_map_refuses_malformed_and_duplicate_rows():
    import pytest

    from casebridge.declared import label_map

    for block in ("a First", "a: First\na: Second", "a:", ""):
        with pytest.raises(ValueError, match="declared"):
            label_map(block)
