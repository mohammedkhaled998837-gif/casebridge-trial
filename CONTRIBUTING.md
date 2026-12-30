# Contributing

Thanks for helping improve Casebridge. It administers legal-aid
clinic operations; it does not provide legal advice, and changes
must keep that boundary clear in code, docs, and CLI text.

## Setup

```bash
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps -e .
```

## Checks (all must pass)

```bash
python -m pytest --cov=casebridge --cov-fail-under=91
ruff check src tests
ruff format --check src tests
mypy
python scripts/check_duplication.py --max-percent 23.6
pip-audit -r requirements-dev.txt
```

CI runs the same gates on Linux, Windows, and macOS across Python
3.10–3.13, plus an anti-duplication cap (merge near-duplicates; the cap
only ratchets down), a dependency audit, and a wheel smoke test.

## Conventions

- Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `ci:`,
  `chore:`), one real change per commit, tree green at each commit.
- Every mutation requires a non-blank `--actor` and writes an audit
  entry in the same transaction.
- Shared service-layer modules (`helpers`, `validation`, `entries`,
  `listing`) are imported as namespaces (`from . import helpers`)
  and called qualified (`helpers.insert_row(...)`); name imports
  stay only where a local variable shadows the module or a name.
- Typed errors with stable codes; exit codes 0/1/2 as documented.
  Never silently clamp, round, or skip invalid input.
- Money is integer USD cents; dates are ISO; SQL values are always
  bound parameters and identifiers come from module allowlists.
- No internal working notes, secrets, `.env` files, databases, or
  client data in the tracked tree — a hygiene test enforces this.
- New behaviour needs behaviour tests through the service layer or
  CLI asserting outcomes, error codes, and exit codes.
- Schema changes are append-only migrations in `store.py`; never
  edit a shipped migration.
- Dependency changes update `uv.lock` and `requirements-dev.txt`
  together (`uv lock`, then `uv export --extra dev ...`).
