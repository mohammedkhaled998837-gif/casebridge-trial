"""Sources appendix guard: every constant the appendix lists must
still exist in code, and heading counts must match the rows.

Reason: the appendix is the reviewer's map of which numbers are
sourced, clinic-chosen, or operator conventions. A row for a deleted
constant (or a wrong count) makes that map lie.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "sources-and-settings.md"
ROW = re.compile(r"\| `([a-z_0-9]+)\.([A-Z_0-9]+)` \|")
HEADING = re.compile(r"^### .* — (\d+) constants$", re.M)


def test_appendix_constants_exist_and_counts_match() -> None:
    text = DOC.read_text(encoding="utf-8")
    rows = ROW.findall(text)
    missing = []
    for module, name in rows:
        source = ROOT / "src" / "casebridge" / f"{module}.py"
        if not source.exists() or not re.search(
            rf"^{name}\s*=", source.read_text(encoding="utf-8"), re.M
        ):
            missing.append(f"{module}.{name}")
    assert not missing, f"appendix lists constants not in code: {missing}"
    counts = [int(n) for n in HEADING.findall(text)]
    assert sum(counts) == len(rows), f"heading counts {counts} do not add up to {len(rows)} rows"
