"""Masked sharing must not leak free-text or identifying columns
that use names outside the earlier masked lists: a volunteer's
skills, a location's area, a campaign's role title, a rota period's
team, and a site key's code."""

from casebridge import csv_import

NOW = "2026-01-05T09:00:00+00:00"

SECRETS = [
    ("volunteers", "Secret asylum interviewing skill"),
    ("locations", "Secret outreach area"),
    ("campaigns", "Secret duty solicitor role"),
    ("rota_periods", "Secret night team"),
    ("site_keys", "SECRET-KEY-CODE-22"),
]


def _seed(store):
    conn = store.conn
    conn.execute("PRAGMA foreign_keys=OFF")
    rows = [
        (
            "INSERT INTO volunteers (full_name, normalized_name, skills, applied_on,"
            " created_at, updated_at) VALUES ('Volunteer', 'volunteer', ?,"
            " '2026-01-05', ?, ?)",
            (SECRETS[0][1], NOW, NOW),
        ),
        (
            "INSERT INTO outreach_locations (name, normalized_name, area, created_at,"
            " updated_at) VALUES ('Hall', 'hall', ?, ?, ?)",
            (SECRETS[1][1], NOW, NOW),
        ),
        (
            "INSERT INTO recruitment_campaigns (title, role_title, created_at, updated_at)"
            " VALUES ('Campaign', ?, ?, ?)",
            (SECRETS[2][1], NOW, NOW),
        ),
        (
            "INSERT INTO rota_periods (code, title, team, starts_on, ends_on, created_at,"
            " updated_at) VALUES ('ROTA-22', 'Rota', ?, '2026-01-05', '2026-01-11', ?, ?)",
            (SECRETS[3][1], NOW, NOW),
        ),
        (
            "INSERT INTO site_keys (code, label, created_at, updated_at)"
            " VALUES (?, 'Front door', ?, ?)",
            (SECRETS[4][1], NOW, NOW),
        ),
    ]
    for sql, params in rows:
        conn.execute(sql, params)
    conn.commit()


def test_masked_export_hides_free_text_and_codes(store):
    _seed(store)
    # Hand check: 5 secrets across 5 registers; every secret is in
    # the plain export and replaced by *** in the masked export.
    assert len(SECRETS) == 5
    for entity, secret in SECRETS:
        plain = csv_import.export_csv_text(store, entity)
        masked = csv_import.export_csv_text(store, entity, masked=True)
        assert secret in plain, entity
        assert secret not in masked, entity
        assert "***" in masked, entity
