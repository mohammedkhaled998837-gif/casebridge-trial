"""A bundle missing a table it should carry must be refused whole.

Dropping ``adverse_parties`` from a current export used to import
cleanly with zero opponents, so a restored clinic silently lost its
conflict-check names. The incomplete file must be rejected before
any row touches the target database, while a genuinely older bundle
that predates a table still imports.
"""

import copy

import pytest
from conftest import ACTOR, make_matter

from casebridge import transfer
from casebridge.errors import ValidationError
from casebridge.store import Store


def test_missing_adverse_parties_table_is_refused_before_touching_data(clinic, tmp_path):
    make_matter(clinic, adverse=["Harbor Properties"])
    bundle = transfer.export_bundle(clinic["store"])
    assert len(bundle["tables"]["adverse_parties"]) == 1
    del bundle["tables"]["adverse_parties"]

    fresh = Store(tmp_path / "fresh.db")
    try:
        with pytest.raises(ValidationError, match="adverse_parties"):
            transfer.import_bundle(fresh, ACTOR, bundle)
        # Hand check: refusal happens before any data lands.
        for table in ("persons", "intakes", "matters", "adverse_parties"):
            count = fresh.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert count == 0, table
    finally:
        fresh.close()


def test_older_bundle_missing_a_later_table_still_imports(clinic, tmp_path):
    make_matter(clinic, adverse=["Harbor Properties"])
    bundle = transfer.export_bundle(clinic["store"])
    # applied_import_files arrived in v43; a v42 bundle never had it.
    older = copy.deepcopy(bundle)
    older["schema_version"] = 42
    del older["tables"]["applied_import_files"]

    fresh = Store(tmp_path / "fresh.db")
    try:
        result = transfer.import_bundle(fresh, ACTOR, older)
        assert result["counts"]["adverse_parties"] == 1
        names = [row[0] for row in fresh.conn.execute("SELECT full_name FROM adverse_parties")]
        assert names == ["Harbor Properties"]
    finally:
        fresh.close()
