"""The anti-duplication gate measures renamed copy-paste, not just clones."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_duplication.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_duplication", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _unit(name: str, label: str) -> str:
    return (
        f"def {name}(value):\n"
        f"    total = value + 1\n"
        f"    label = {label!r}\n"
        "    if total > 10:\n"
        "        total = total - 2\n"
        "    elif total < 0:\n"
        "        total = 0\n"
        "    result = total * 3\n"
        "    return label, result\n"
    )


def test_renamed_copy_counts_as_duplication(tmp_path: Path) -> None:
    (tmp_path / "alpha.py").write_text(_unit("alpha_report", "alpha"))
    (tmp_path / "beta.py").write_text(_unit("beta_report", "beta"))
    percent, duplicated, total, files = _load().duplication_percent(tmp_path)
    assert files == 2
    assert duplicated == total
    assert percent == 100.0


def test_distinct_code_is_not_duplication(tmp_path: Path) -> None:
    (tmp_path / "alpha.py").write_text(_unit("alpha_report", "alpha"))
    (tmp_path / "beta.py").write_text(
        "import math\n\n\ndef beta(values):\n    return math.fsum(values) / len(values)\n"
    )
    percent, _duplicated, _total, _files = _load().duplication_percent(tmp_path)
    assert percent == 0.0


def test_cap_blocks_above_and_passes_below(tmp_path: Path) -> None:
    (tmp_path / "alpha.py").write_text(_unit("alpha_report", "alpha"))
    (tmp_path / "beta.py").write_text(_unit("beta_report", "beta"))
    module = _load()
    assert module.main(["--scope", str(tmp_path), "--max-percent", "50"]) == 1
    assert module.main(["--scope", str(tmp_path), "--max-percent", "100"]) == 0


def test_empty_scope_fails(tmp_path: Path) -> None:
    assert _load().main(["--scope", str(tmp_path), "--max-percent", "100"]) == 2


def test_future_annotations_only_where_type_checking() -> None:
    """Python >= 3.10 evaluates the annotations used here at runtime, so
    the future import is boilerplate except in modules whose annotations
    name TYPE_CHECKING-only imports."""
    package = SCRIPT.parent.parent / "src" / "casebridge"
    offenders = [
        path.name
        for path in sorted(package.glob("*.py"))
        if "from __future__ import annotations" in path.read_text()
        and "TYPE_CHECKING" not in path.read_text()
    ]
    assert offenders == []
