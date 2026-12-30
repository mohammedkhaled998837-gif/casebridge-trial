"""Shared row_exists/insert_created: declared-field existence and
created-only inserts replacing hand-written SQL in service modules."""

import pytest

from casebridge.errors import ValidationError
from casebridge.helpers import get_row, insert_created, insert_fields, row_exists


def test_row_exists_matches_hand_written_select(store) -> None:
    with store.write() as conn:
        template_id = insert_fields(
            conn,
            "checklist_templates",
            name="Intake",
            normalized_name="intake",
            issue_area="housing",
        )
        assert not row_exists(conn, "checklist_template_items", template_id=template_id)
        item_id = insert_created(
            conn, "checklist_template_items", template_id=template_id, name="ID check"
        )
        assert row_exists(conn, "checklist_template_items", template_id=template_id)
        assert row_exists(
            conn, "checklist_template_items", template_id=template_id, name="ID check"
        )
        assert not row_exists(
            conn, "checklist_template_items", template_id=template_id, name="Other"
        )
        hand = conn.execute(
            "SELECT id FROM checklist_template_items WHERE template_id = ? AND name = ?",
            (template_id, "ID check"),
        ).fetchone()
        assert hand is not None and int(hand[0]) == item_id


def test_insert_created_stamps_created_at_only(store) -> None:
    with store.write() as conn:
        template_id = insert_fields(
            conn, "checklist_templates", name="Court", normalized_name="court", issue_area="family"
        )
        item_id = insert_created(
            conn,
            "checklist_template_items",
            template_id=template_id,
            name="Bundle",
            required=0,
            sort_order=3,
        )
        row = dict(get_row(conn, "checklist_template_items", item_id))
    assert row["name"] == "Bundle"
    assert row["required"] == 0
    assert row["sort_order"] == 3
    assert row["created_at"]
    assert "updated_at" not in row


def test_row_exists_and_insert_created_refuse_bad_declarations(store) -> None:
    with store.write() as conn:
        with pytest.raises(ValidationError):
            row_exists(conn, "no_such_table", name="x")
        with pytest.raises(ValidationError):
            row_exists(conn, "checklist_template_items")
        with pytest.raises(ValidationError):
            insert_created(conn, "no_such_table", name="x")
        with pytest.raises(ValidationError):
            insert_created(conn, "checklist_template_items", created_at="2026-01-01")
        with pytest.raises(ValidationError):
            insert_created(conn, "checklist_template_items")
