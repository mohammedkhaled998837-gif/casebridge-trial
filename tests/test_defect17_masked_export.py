"""Masked export is shared without client data, so identifying and
free-text columns must not leak just because their column name was
not in the original masked list."""

from casebridge import csv_import

NOW = "2026-01-05T09:00:00+00:00"

SECRETS = {
    "panel_members": "Secret Panel Person",
    "visitor_visits": "SECRET-BADGE-9",
    "credentials": "SECRET-REF-123",
    "decisions": "Secret Client Settlement",
    "programmes": "Secret programme description",
    "partners": "Secret Partner Org",
    "qa_actions": "Secret QA description",
    "chemical_stock_moves": "Secret stock reason",
}


def _seed(store):
    conn = store.conn
    # Export reads these registers alone; parent rows are irrelevant
    # to masking, so seed the register rows directly.
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute(
        "INSERT INTO panel_members (panel_id, display_name, created_at, updated_at)"
        " VALUES (1, ?, ?, ?)",
        (SECRETS["panel_members"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO visitor_visits (host_staff_id, visitor_name, badge_code,"
        " signed_in_at, created_at, updated_at) VALUES (1, 'Visitor', ?, ?, ?, ?)",
        (SECRETS["visitor_visits"], NOW, NOW, NOW),
    )
    conn.execute(
        "INSERT INTO interpreter_credentials (interpreter_id, reference,"
        " created_at, updated_at) VALUES (1, ?, ?, ?)",
        (SECRETS["credentials"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO governance_decisions (meeting_id, title, created_at, updated_at)"
        " VALUES (1, ?, ?, ?)",
        (SECRETS["decisions"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO programmes (name, normalized_name, description, created_at, updated_at)"
        " VALUES ('Housing', 'housing', ?, ?, ?)",
        (SECRETS["programmes"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO partners (organisation, normalized_name, created_at, updated_at)"
        " VALUES (?, 'secret partner org', ?, ?)",
        (SECRETS["partners"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO qa_actions (review_id, description, owner_id, due_on,"
        " created_at, updated_at) VALUES (1, ?, 1, '2026-02-01', ?, ?)",
        (SECRETS["qa_actions"], NOW, NOW),
    )
    conn.execute(
        "INSERT INTO chemical_stock_moves (chemical_id, moved_by_staff_id, moved_on,"
        " delta_containers, reason, created_at, updated_at)"
        " VALUES (1, 1, '2026-01-05', -1, ?, ?, ?)",
        (SECRETS["chemical_stock_moves"], NOW, NOW),
    )
    conn.commit()


def test_masked_export_hides_identifying_free_text(store):
    _seed(store)
    for entity, secret in SECRETS.items():
        masked = csv_import.export_csv_text(store, entity, masked=True)
        plain = csv_import.export_csv_text(store, entity)
        # Hand check: 8 entities, each secret present unmasked,
        # absent masked, replaced by ***.
        assert secret in plain, entity
        assert secret not in masked, entity
        assert "***" in masked, entity
