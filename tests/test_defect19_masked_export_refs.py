"""Masked sharing must not leak identifying references or free text
that happen to use column names outside the first masked list."""

from casebridge import csv_import

NOW = "2026-01-05T09:00:00+00:00"

SECRETS = [
    ("destruction_log", "SECRET-CERTIFICATE-19"),
    ("funder_queries", "Secret funder question about a client"),
    ("journey_maps", "Secret persona with a rare condition"),
    ("probono_members", "Secret Law Firm"),
    ("annual_figures", "Secret annual figure label"),
    ("supplier_invoices", "SECRET-INVOICE-19"),
    ("assets", "SECRET-ASSET-TAG-19"),
    ("assets", "Secret asset cupboard"),
    ("insurance_policies", "Secret Insurer"),
    ("insurance_policies", "SECRET-POLICY-19"),
    ("insurance_claims", "SECRET-CLAIM-19"),
    ("it_systems", "Secret Software Vendor"),
    ("language_provisions", "Secret Interpreter Provider"),
]


def _seed(store):
    conn = store.conn
    conn.execute("PRAGMA foreign_keys=OFF")
    rows = [
        (
            "INSERT INTO destruction_log (retention_item_id, record_type, entity_id,"
            " destroyed_on, certificate_ref, created_at)"
            " VALUES (1, 'person', 1, '2026-01-05', ?, ?)",
            (SECRETS[0][1], NOW),
        ),
        (
            "INSERT INTO funder_report_queries (pack_id, question, raised_on, due_on,"
            " created_at, updated_at) VALUES (1, ?, '2026-01-05', '2026-02-05', ?, ?)",
            (SECRETS[1][1], NOW, NOW),
        ),
        (
            "INSERT INTO journey_maps (name, persona, created_at, updated_at)"
            " VALUES ('Journey', ?, ?, ?)",
            (SECRETS[2][1], NOW, NOW),
        ),
        (
            "INSERT INTO probono_members (full_name, normalized_name, firm,"
            " created_at, updated_at) VALUES ('Member', 'member', ?, ?, ?)",
            (SECRETS[3][1], NOW, NOW),
        ),
        (
            "INSERT INTO annual_report_figures (report_id, key, label, value,"
            " created_at, updated_at) VALUES (1, 'cases', ?, 7, ?, ?)",
            (SECRETS[4][1], NOW, NOW),
        ),
        (
            "INSERT INTO supplier_invoices (purchase_order_id, invoice_ref, amount_cents,"
            " received_on, due_on, created_at, updated_at)"
            " VALUES (1, ?, 12345, '2026-01-05', '2026-02-05', ?, ?)",
            (SECRETS[5][1], NOW, NOW),
        ),
        (
            "INSERT INTO assets (tag, name, location, created_at, updated_at)"
            " VALUES (?, 'Laptop', ?, ?, ?)",
            (SECRETS[6][1], SECRETS[7][1], NOW, NOW),
        ),
        (
            "INSERT INTO insurance_policies (insurer, policy_ref, cover_type, starts_on,"
            " ends_on, created_at, updated_at)"
            " VALUES (?, ?, 'liability', '2026-01-01', '2027-01-01', ?, ?)",
            (SECRETS[8][1], SECRETS[9][1], NOW, NOW),
        ),
        (
            "INSERT INTO insurance_claims (policy_id, claim_ref, title, incident_on,"
            " reported_on, amount_claimed_cents, created_at, updated_at)"
            " VALUES (1, ?, 'Claim', '2026-01-02', '2026-01-03', 5000, ?, ?)",
            (SECRETS[10][1], NOW, NOW),
        ),
        (
            "INSERT INTO it_systems (name, name_key, vendor, created_at, updated_at)"
            " VALUES ('Case system', 'case system', ?, ?, ?)",
            (SECRETS[11][1], NOW, NOW),
        ),
        (
            "INSERT INTO language_provisions (plan_id, language, provider,"
            " created_at, updated_at) VALUES (1, 'ar', ?, ?, ?)",
            (SECRETS[12][1], NOW, NOW),
        ),
    ]
    for sql, params in rows:
        conn.execute(sql, params)
    conn.commit()


def test_masked_export_hides_references_and_free_text(store):
    _seed(store)
    # Hand check: 13 secrets across 11 registers; every secret is in
    # the plain export and replaced by *** in the masked export.
    assert len(SECRETS) == 13
    for entity, secret in SECRETS:
        plain = csv_import.export_csv_text(store, entity)
        masked = csv_import.export_csv_text(store, entity, masked=True)
        assert secret in plain, entity
        assert secret not in masked, entity
        assert "***" in masked, entity
