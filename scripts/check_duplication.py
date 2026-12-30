#!/usr/bin/env python3
"""Anti-duplication gate: measure near-duplicate code and enforce a cap.

Method: every Python file under the scope directory is tokenised and each
source line is normalised (non-keyword names -> ID, strings -> STR,
numbers -> NUM; comments and blank lines dropped). A window of WINDOW
consecutive normalised lines that occurs more than once marks all of its
lines as duplicated. The score is duplicated lines as a percentage of all
normalised lines. Identifier normalisation is deliberate: copy-pasted
units renamed per domain are exactly what this gate exists to catch.

The cap only ratchets down: lower --max-percent as duplication is merged
away, never raise it to make a change pass.
"""

from __future__ import annotations

import argparse
import io
import keyword
import sys
import tokenize
from collections import defaultdict
from pathlib import Path

WINDOW = 8
SKIP_TYPES = frozenset(
    {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
)


def normalised_lines(path: Path) -> list[str]:
    """Return one normalised token string per non-blank source line."""
    lines: dict[int, list[str]] = defaultdict(list)
    source = path.read_text(encoding="utf-8")
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type in SKIP_TYPES:
            continue
        if tok.type == tokenize.NAME and not keyword.iskeyword(tok.string):
            text = "ID"
        elif tok.type == tokenize.STRING:
            text = "STR"
        elif tok.type == tokenize.NUMBER:
            text = "NUM"
        else:
            text = tok.string
        lines[tok.start[0]].append(text)
    return [" ".join(lines[number]) for number in sorted(lines)]


def duplication_percent(scope: Path) -> tuple[float, int, int, int]:
    """Return (percent, duplicated_lines, total_lines, file_count)."""
    per_file = {path: normalised_lines(path) for path in sorted(scope.rglob("*.py"))}
    total = sum(len(lines) for lines in per_file.values())
    if total == 0:
        return 0.0, 0, 0, len(per_file)
    windows: dict[tuple[str, ...], list[tuple[Path, int]]] = defaultdict(list)
    for path, lines in per_file.items():
        for start in range(len(lines) - WINDOW + 1):
            windows[tuple(lines[start : start + WINDOW])].append((path, start))
    covered: dict[Path, set[int]] = defaultdict(set)
    for occurrences in windows.values():
        if len(occurrences) > 1:
            for path, start in occurrences:
                covered[path].update(range(start, start + WINDOW))
    duplicated = sum(len(lines) for lines in covered.values())
    return 100.0 * duplicated / total, duplicated, total, len(per_file)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", default="src/casebridge", help="directory to measure")
    parser.add_argument(
        "--max-percent",
        type=float,
        required=True,
        help="cap; exit 1 when measured duplication exceeds it",
    )
    args = parser.parse_args(argv)
    percent, duplicated, total, files = duplication_percent(Path(args.scope))
    if total == 0:
        print(f"FAIL: no Python lines measured under {args.scope!r}; wrong scope?")
        return 2
    print(
        f"duplication: {percent:.2f}% ({duplicated}/{total} normalised lines, "
        f"{files} files, window {WINDOW}) cap {args.max_percent:.2f}%"
    )
    if percent > args.max_percent:
        print("FAIL: duplication above cap; merge near-duplicates instead of raising it")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
