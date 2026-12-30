"""Clean-checkout collection guard: tests.* imports must resolve.

150 test files import from ``tests.conftest`` (plus cross-test imports).
Without the repo root on pytest's ``pythonpath`` a clean copy fails
collection with ``No module named 'tests'`` when run via the pytest
binary with no external PYTHONPATH. The approved pattern keeps both
``src`` and ``.`` declared in pyproject.toml.
"""

from __future__ import annotations

import re
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_pytest_pythonpath_includes_src_and_repo_root() -> None:
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r"^pythonpath\s*=\s*\[(.*?)\]", text, flags=re.MULTILINE)
    assert match is not None, "pytest pythonpath must be declared in pyproject.toml"
    entries = re.findall(r'"([^"]+)"', match.group(1))
    assert entries == ["src", "."]


def test_tests_package_imports_resolve() -> None:
    from tests.conftest import ACTOR

    assert ACTOR
