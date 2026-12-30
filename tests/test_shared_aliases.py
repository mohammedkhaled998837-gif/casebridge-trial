"""Shared type aliases are the exact types they name, via both facades."""

from casebridge import entries, helpers


def test_shared_aliases_are_exact_types() -> None:
    assert entries.Counts == dict[str, int]
    assert entries.StrList == list[str]
    assert entries.OptRecord == entries.Record | None
    assert entries.OptText == str | None


def test_helpers_reexports_shared_aliases() -> None:
    assert helpers.Counts is entries.Counts
    assert helpers.StrList is entries.StrList
    assert helpers.OptRecord is entries.OptRecord
    assert helpers.OptText is entries.OptText
