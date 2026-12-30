"""Tables the generic row fetcher may touch.

Derived from the schema migrations' CREATE TABLE statements so the
allowlist can never drift from the schema. Internal bookkeeping
tables are excluded: they are never fetched by id through the
generic path. Identifiers never come from user input; this allowlist
keeps that true if a caller is added later.
"""

import re

from . import entries
from .schema import MIGRATIONS

_INTERNAL = frozenset(
    {
        "adverse_parties",
        "applied_import_files",
        "audit_log",
        "session_interpreters",
        "session_staff",
    }
)
_CREATE = re.compile(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)")

# Table -> schema version that first created it, from the migrations.
TABLE_VERSIONS: entries.Counts = {}
for _version, _statements in MIGRATIONS.items():
    for _statement in _statements:
        if (match := _CREATE.search(_statement)) is not None:
            TABLE_VERSIONS.setdefault(match.group(1), _version)

TABLES = frozenset(TABLE_VERSIONS) - _INTERNAL
