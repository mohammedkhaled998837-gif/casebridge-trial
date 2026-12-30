"""Shared insert_row/update_row: timestamps, audit, stored-row return."""

from __future__ import annotations

import pytest

from casebridge.errors import NotFoundError, RuleError, StateError, ValidationError
from casebridge.helpers import (
    actor_day_note,
    add_names,
    before_day,
    check_ref,
    check_transition,
    child_count,
    child_rows,
    count,
    day_note,
    fetch_dict,
    fetch_status,
    field_sum,
    field_totals,
    first_row,
    flag_totals,
    flagged,
    group_counts,
    group_entries,
    insert_audited,
    insert_fields,
    insert_row,
    keep_empty,
    keep_none,
    keep_unless,
    lengths,
    list_audit,
    matching,
    must_row,
    or_stored,
    parent_fields,
    query_dicts,
    require_active,
    require_order,
    require_status,
    require_unique_code,
    row_count,
    row_date,
    select,
    select_rows,
    status_count,
    sum_rows,
    total,
    transition_inputs,
    transitions,
    update_audited,
    update_fields,
    update_row,
)


def test_insert_row_stamps_audits_and_returns_stored_row(store) -> None:
    with store.write() as conn:
        row = insert_row(
            conn, "coordinator", "journey_maps", "journey.map_created", "name", ("Intake path",)
        )
    assert row["name"] == "Intake path"
    assert row["status"] == "draft"  # schema default preserved
    assert row["created_at"] == row["updated_at"]
    entries = list_audit(store, entity="journey_maps")
    assert [(e["action"], e["entity_id"], e["detail"]) for e in entries] == [
        ("journey.map_created", row["id"], "")
    ]


def test_update_row_sets_fields_audits_detail_and_returns_row(store) -> None:
    with store.write() as conn:
        row = insert_row(
            conn, "coordinator", "journey_maps", "journey.map_created", "name", ("Path",)
        )
        updated = update_row(
            conn,
            "coordinator",
            "journey_maps",
            int(row["id"]),
            "journey.map_transition",
            "status review_on",
            ("active", "2026-02-01"),
            audit_detail="active",
        )
    assert updated["status"] == "active"
    assert updated["review_on"] == "2026-02-01"
    assert updated["created_at"] == row["created_at"]
    entries = list_audit(store, entity="journey_maps")
    assert entries[0]["action"] == "journey.map_transition"
    assert entries[0]["detail"] == "active"


def test_insert_audited_returns_id_and_audits_like_insert_row(store) -> None:
    with store.write() as conn:
        row_id = insert_audited(
            conn,
            "coordinator",
            "journey_maps",
            "journey.map_created",
            name="Path",
            audit_detail="Path",
        )
        row = conn.execute("SELECT * FROM journey_maps WHERE id = ?", (row_id,)).fetchone()
    assert row["name"] == "Path"
    assert row["created_at"] == row["updated_at"]
    entries = list_audit(store, entity="journey_maps")
    assert [(e["action"], e["entity_id"], e["detail"]) for e in entries] == [
        ("journey.map_created", row_id, "Path")
    ]
    with store.write() as conn:
        with pytest.raises(ValidationError):
            insert_audited(conn, "coordinator", "nope", "x.created", name="Path")


def test_update_audited_updates_audits_and_missing_id_raises(store) -> None:
    with store.write() as conn:
        row_id = insert_audited(
            conn, "coordinator", "journey_maps", "journey.map_created", name="Path"
        )
        update_audited(
            conn,
            "coordinator",
            "journey_maps",
            row_id,
            "journey.map_transition",
            status="active",
            audit_detail="active",
        )
        row = conn.execute("SELECT * FROM journey_maps WHERE id = ?", (row_id,)).fetchone()
    assert row["status"] == "active"
    entries = list_audit(store, entity="journey_maps")
    assert entries[0]["action"] == "journey.map_transition"
    assert entries[0]["detail"] == "active"
    # Missing id raises the same NotFoundError update_row's fetch raised,
    # and the whole transaction (audit included) rolls back.
    with pytest.raises(NotFoundError, match="journey map 9999 not found"):
        with store.write() as conn:
            update_audited(
                conn, "coordinator", "journey_maps", 9999, "journey.map_transition", status="active"
            )
    assert len(list_audit(store, entity="journey_maps")) == 2
    with store.write() as conn:
        with pytest.raises(ValidationError, match="unknown table"):
            update_audited(conn, "coordinator", "nope", True, "x.updated", status="active")
        # Column-declaration errors precede the id check, as in the
        # old update_row (update -> audit -> fetch validation).
        with pytest.raises(ValidationError, match="mixed column declarations"):
            update_audited(
                conn,
                "coordinator",
                "journey_maps",
                True,
                "x.updated",
                "status",
                ("active",),
                status="active",
            )
        with pytest.raises(ValidationError, match="positive integer"):
            update_audited(conn, "coordinator", "journey_maps", True, "x.updated", status="active")


def test_insert_row_rejects_unknown_table_and_reserved_columns(store) -> None:
    with store.write() as conn:
        with pytest.raises(ValidationError):
            insert_row(conn, "coordinator", "nope", "x.created", "name", ("Path",))
        with pytest.raises(ValidationError):
            insert_row(conn, "coordinator", "journey_maps", "x.created", "id name", (7, "Path"))
        with pytest.raises(ValidationError):
            insert_row(conn, "coordinator", "journey_maps", "x.created", "name persona", ("Path",))
        with pytest.raises(ValidationError):
            update_row(conn, "coordinator", "journey_maps", 1, "x.updated", "updated_at", ("now",))


def test_insert_fields_stamps_without_audit_and_returns_id(store) -> None:
    with store.write() as conn:
        row_id = insert_fields(conn, "journey_maps", "name status", ("Path", "active"))
        row = conn.execute("SELECT * FROM journey_maps WHERE id = ?", (row_id,)).fetchone()
    assert row["name"] == "Path"
    assert row["status"] == "active"
    assert row["created_at"] == row["updated_at"]
    assert list_audit(store, entity="journey_maps") == []


def test_update_fields_sets_fields_without_audit_or_fetch(store) -> None:
    with store.write() as conn:
        row_id = insert_fields(conn, "journey_maps", "name", ("Path",))
        update_fields(conn, "journey_maps", row_id, "status", ("archived",))
        # A missing id is a silent no-op, like the hand-written UPDATE.
        update_fields(conn, "journey_maps", row_id + 999, "status", ("active",))
        row = conn.execute("SELECT * FROM journey_maps WHERE id = ?", (row_id,)).fetchone()
    assert row["status"] == "archived"
    assert list_audit(store, entity="journey_maps") == []


def test_keyword_fields_declare_columns_beside_values(store) -> None:
    with store.write() as conn:
        row = insert_row(
            conn, "coordinator", "journey_maps", "journey.map_created", name="Path", status="active"
        )
        updated = update_row(
            conn, "coordinator", "journey_maps", int(row["id"]), "x.updated", status="archived"
        )
        row_id = insert_fields(conn, "journey_maps", name="Other")
        update_fields(conn, "journey_maps", row_id, status="active")
        with pytest.raises(ValidationError):
            insert_fields(conn, "journey_maps", "name", ("Mixed",), status="active")
        with pytest.raises(ValidationError):
            insert_row(conn, "coordinator", "journey_maps", "x.created", id=7, name="Path")
    assert updated["status"] == "archived"
    fetched = store.conn.execute(
        "SELECT status FROM journey_maps WHERE id = ?", (row_id,)
    ).fetchone()
    assert fetched["status"] == "active"


def test_project_projects_and_renames_in_order() -> None:
    from casebridge.helpers import project

    entry = {"id": 7, "kind": "x", "note": "private"}
    assert project(entry, "entry_id=id kind") == {"entry_id": 7, "kind": "x"}
    assert list(project(entry, "kind entry_id=id")) == ["kind", "entry_id"]
    with pytest.raises(KeyError):
        project(entry, "missing")


def test_project_all_projects_each_entry_in_order() -> None:
    from casebridge.helpers import project_all

    entries = [{"id": 1, "kind": "a"}, {"id": 2, "kind": "b"}]
    assert project_all(entries, "entry_id=id kind") == [
        {"entry_id": 1, "kind": "a"},
        {"entry_id": 2, "kind": "b"},
    ]
    assert project_all([], "id") == []


def test_detail_row_returns_row_dict_and_day(store) -> None:
    from datetime import date

    from casebridge.errors import NotFoundError
    from casebridge.helpers import detail_row

    with store.write() as conn:
        row_id = insert_fields(conn, "journey_maps", "name", ("Path",))
        item, day = detail_row(conn, "journey_maps", row_id, date(2026, 1, 2))
        assert item["name"] == "Path"
        assert day == date(2026, 1, 2)
        _, today = detail_row(conn, "journey_maps", row_id)
        assert today == date.today()
        with pytest.raises(NotFoundError):
            detail_row(conn, "journey_maps", row_id + 999)


def test_row_count_counts_with_bound_params(store) -> None:
    with store.write() as conn:
        insert_fields(conn, "journey_maps", "name status", ("Path", "active"))
        insert_fields(conn, "journey_maps", "name status", ("Other", "draft"))
        assert row_count(conn, "journey_maps") == 2
        assert row_count(conn, "journey_maps WHERE status = ?", ("active",)) == 1
        assert row_count(conn, "journey_maps WHERE status = ?", ("missing",)) == 0


def test_row_count_rejects_unknown_table_and_statement_tail(store) -> None:
    with store.write() as conn:
        with pytest.raises(ValidationError):
            row_count(conn, "nope WHERE id = ?", (1,))
        with pytest.raises(ValidationError):
            row_count(conn, "journey_maps; DROP TABLE journey_maps")
        with pytest.raises(ValidationError):
            row_count(conn, "")


def test_sum_rows_sums_column_and_empty_is_zero(store) -> None:
    with store.write() as conn:
        assert sum_rows(conn, "id", "journey_maps") == 0
        first = insert_fields(conn, "journey_maps", "name", ("Path",))
        second = insert_fields(conn, "journey_maps", "name", ("Other",))
        assert sum_rows(conn, "id", "journey_maps") == first + second
        assert sum_rows(conn, "id", "journey_maps WHERE id = ?", (first,)) == first


def test_sum_rows_rejects_bad_column_and_tail(store) -> None:
    with store.write() as conn:
        with pytest.raises(ValidationError):
            sum_rows(conn, "id); DROP TABLE journey_maps", "journey_maps")
        with pytest.raises(ValidationError):
            sum_rows(conn, "id", "nope")


def test_group_counts_groups_and_seeds_defaults(store) -> None:
    with store.write() as conn:
        insert_fields(conn, "journey_maps", "name status", ("Path", "active"))
        insert_fields(conn, "journey_maps", "name status", ("Other", "active"))
        insert_fields(conn, "journey_maps", "name status", ("Third", "draft"))
        assert group_counts(conn, "status", "journey_maps") == {"active": 2, "draft": 1}
        seeded = group_counts(
            conn,
            "status",
            "journey_maps WHERE status = ?",
            ("active",),
            defaults=("draft", "active", "archived"),
        )
        assert seeded == {"draft": 0, "active": 2, "archived": 0}
        assert list(seeded) == ["draft", "active", "archived"]


def test_group_counts_rejects_bad_column_and_tail(store) -> None:
    with store.write() as conn:
        with pytest.raises(ValidationError):
            group_counts(conn, "status; DROP TABLE journey_maps", "journey_maps")
        with pytest.raises(ValidationError):
            group_counts(conn, "status", "nope")


def test_aggregate_tail_rejects_nested_statements_and_internal_join(store) -> None:
    with store.write() as conn:
        for tail in (
            "journey_maps UNION SELECT COUNT(*) FROM audit_log",
            "journey_maps WHERE id IN (SELECT id FROM audit_log)",
            "journey_maps JOIN audit_log ON audit_log.entity_id = journey_maps.id",
            "journey_maps -- comment",
            "journey_maps /* comment */",
        ):
            with pytest.raises(ValidationError):
                row_count(conn, tail)
        # A join against a known table stays allowed.
        assert row_count(conn, "journey_maps j JOIN journey_maps o ON o.id = j.id") == 0


def test_group_entries_counts_first_seen_order_and_where() -> None:
    entries = [
        {"kind": "ladder", "status": "in_service"},
        {"kind": "tower", "status": "quarantined"},
        {"kind": "ladder", "status": "in_service"},
        {"kind": "ladder", "status": "retired"},
    ]
    assert group_entries(entries, "kind") == {"ladder": 3, "tower": 1}
    assert list(group_entries(entries, "kind")) == ["ladder", "tower"]
    assert group_entries(entries, "kind", where=("status", "in_service")) == {"ladder": 2}
    assert group_entries([], "kind") == {}


def test_field_totals_declared_order_zeros_and_refusals() -> None:
    entries = [
        {"status": "sent"},
        {"status": "prepared"},
        {"status": "sent"},
        {"status": "cancelled"},
        {"status": None},
    ]
    totals = field_totals(entries, "status", "prepared sent delivered")
    assert totals == {"prepared": 1, "sent": 2, "delivered": 0}
    assert list(totals) == ["prepared", "sent", "delivered"]
    assert field_totals([], "status", "prepared sent") == {"prepared": 0, "sent": 0}
    for field, keys in (
        ("status", ""),
        ("status", "sent sent"),
        ("status", "sent 9x"),
        ("sta tus", "sent"),
    ):
        with pytest.raises(ValidationError, match="invalid field_totals"):
            field_totals(entries, field, keys)
    with pytest.raises(KeyError):
        field_totals([{"other": "sent"}], "status", "sent")


def test_flag_totals_declared_order_and_refusals() -> None:
    entries = [
        {"overdue": True, "ready": False},
        {"overdue": True, "ready": True},
        {"overdue": 0, "ready": 1},
    ]
    totals = flag_totals(entries, "ready overdue")
    assert totals == {"ready": 2, "overdue": 2}
    assert list(totals) == ["ready", "overdue"]
    assert flag_totals([], "ready overdue") == {"ready": 0, "overdue": 0}
    for bad in ("", "ready ready", "ready 9x"):
        with pytest.raises(ValidationError, match="invalid flag_totals"):
            flag_totals(entries, bad)
    with pytest.raises(KeyError):
        flag_totals([{"ready": True}], "ready overdue")


def test_transition_inputs_order_and_field_names() -> None:
    from datetime import date

    actor, outcome, day, note = transition_inputs(
        " coordinator ",
        "received",
        ("received", "returned"),
        "2026-02-03",
        " handed back ",
        "outcome/on/note:500",
    )
    assert (actor, outcome, day, note) == (
        "coordinator",
        "received",
        date(2026, 2, 3),
        "handed back",
    )
    # Omitted day defaults to today; omitted note is blank.
    _, _, day, note = transition_inputs(
        "a", "received", ("received",), None, None, "outcome/on/note"
    )
    assert day == date.today()
    assert note == ""
    # Error precedence: actor first, then choice, then day, then note,
    # each naming the caller's field.
    with pytest.raises(ValidationError, match="actor"):
        transition_inputs("", "bogus", ("received",), "not-a-date", 3, "outcome/on/note")
    with pytest.raises(ValidationError, match="outcome must be one of"):
        transition_inputs("a", "bogus", ("received",), "not-a-date", 3, "outcome/on/note")
    with pytest.raises(ValidationError, match="inspected_on must be an ISO date"):
        transition_inputs(
            "a", "received", ("received",), "not-a-date", 3, "outcome/inspected_on/note"
        )
    with pytest.raises(ValidationError, match="defect_detail must be a string"):
        transition_inputs("a", "received", ("received",), None, 3, "outcome/on/defect_detail:500")
    with pytest.raises(ValidationError, match="defect_detail must be at most 5 characters"):
        transition_inputs(
            "a", "received", ("received",), None, "123456", "outcome/on/defect_detail:5"
        )
    for bad in ("outcome/on", "outcome//note", "outcome/on/note:x", "outcome/on/:500", ""):
        with pytest.raises(ValidationError, match="invalid transition fields"):
            transition_inputs("a", "received", ("received",), None, None, bad)


def test_day_note_and_actor_day_note_order_and_defaults() -> None:
    from datetime import date

    day, note = day_note("2026-02-03", "inspected_on", " handed back ")
    assert (day, note) == (date(2026, 2, 3), "handed back")
    day, note = day_note(None, "inspected_on", None)
    assert day == date.today()
    assert note == ""
    actor, day, note = actor_day_note(" coordinator ", "2026-02-03", "on", " done ")
    assert (actor, day, note) == ("coordinator", date(2026, 2, 3), "done")
    actor, day, note = actor_day_note("a", None, "on", None)
    assert (actor, day, note) == ("a", date.today(), "")
    # Error precedence: actor first, then day, then note, each naming
    # the caller's field exactly as the hand-written pair did.
    with pytest.raises(ValidationError, match="actor"):
        actor_day_note("", "not-a-date", "on", 3)
    with pytest.raises(ValidationError, match="inspected_on must be an ISO date"):
        actor_day_note("a", "not-a-date", "inspected_on", 3)
    with pytest.raises(ValidationError, match="note must be a string"):
        actor_day_note("a", None, "on", 3)
    with pytest.raises(ValidationError, match="inspected_on must be an ISO date"):
        day_note("not-a-date", "inspected_on", 3)
    with pytest.raises(ValidationError, match="note must be a string"):
        day_note(None, "inspected_on", 3)


def test_derive_due_interval_field_fixed_and_live_rules() -> None:
    from datetime import date

    from casebridge.helpers import derive_due

    day = date(2026, 2, 10)
    entry = {"status": "in_service", "last_on": "2026-01-01", "interval_days": 30}
    due = derive_due(entry, day, "last_on interval_days next_due_on overdue")
    assert due == date(2026, 1, 31)
    assert entry["next_due_on"] == "2026-01-31"
    assert entry["overdue"] is True
    # Terminal status is never overdue, even with no last date.
    entry = {"status": "retired", "last_on": None, "interval_days": 30}
    assert derive_due(entry, day, "last_on interval_days next_due_on overdue") is None
    assert entry["next_due_on"] is None
    assert entry["overdue"] is False
    # Live with no last date counts overdue; fixed interval works.
    entry = {"status": "active", "last_on": None}
    derive_due(entry, day, "last_on 30 next_due_on overdue", active=("active", "treatment"))
    assert entry["overdue"] is True
    # Active-set rule: a status outside the set is not live.
    entry = {"status": "paused", "last_on": "2026-01-01"}
    derive_due(entry, day, "last_on 30 next_due_on overdue", active=("active",))
    assert entry["next_due_on"] == "2026-01-31"
    assert entry["overdue"] is False
    # Due today is not overdue (strictly before).
    entry = {"status": "in_use", "last_on": "2026-01-11", "interval_days": 30}
    derive_due(entry, day, "last_on interval_days next_due_on overdue")
    assert entry["overdue"] is False

    for bad in ("last_on interval_days next_due_on", "last-on 30 next_due_on overdue", ""):
        with pytest.raises(ValidationError, match="invalid derive_due spec"):
            derive_due(entry, day, bad)


def test_choice_day_inputs_order_and_field_names() -> None:
    from datetime import date

    from casebridge.helpers import choice_day_inputs

    assert choice_day_inputs(" a ", "active", ("active",), "2026-02-03", "status/on") == (
        "a",
        "active",
        date(2026, 2, 3),
    )
    assert choice_day_inputs("a", "active", ("active",), None)[2] == date.today()
    with pytest.raises(ValidationError, match="outcome must be one of"):
        choice_day_inputs("a", "bogus", ("active",), "not-a-date", "outcome/held_on")
    with pytest.raises(ValidationError, match="held_on must be an ISO date"):
        choice_day_inputs("a", "active", ("active",), "not-a-date", "outcome/held_on")
    for bad in ("status", "status/on/note", "/on", ""):
        with pytest.raises(ValidationError, match="invalid transition fields"):
            choice_day_inputs("a", "active", ("active",), None, bad)


def test_select_rows_declared_tail_with_bound_params(store) -> None:
    with store.write() as conn:
        insert_row(conn, "coordinator", "journey_maps", "journey.map_created", "name", ("B",))
        insert_row(conn, "coordinator", "journey_maps", "journey.map_created", "name", ("A",))
        rows = select_rows(conn, "journey_maps WHERE status = ? ORDER BY name", ("draft",))
        assert [row["name"] for row in rows] == ["A", "B"]
        assert select_rows(conn, "journey_maps WHERE status = ?", ("active",)) == []
        for bad in (
            "nope",
            "journey_maps; DROP TABLE journey_maps",
            "",
            "journey_maps m, sqlite_master s",
        ):
            with pytest.raises(ValidationError, match="unknown aggregate tail"):
                select_rows(conn, bad)


def test_transitions_and_check_transition_wording() -> None:
    allowed = transitions("draft>active,retired;active>retired;retired>")
    assert allowed == {
        "draft": frozenset({"active", "retired"}),
        "active": frozenset({"retired"}),
        "retired": frozenset(),
    }
    check_transition("draft", allowed, "active", "journey map")
    with pytest.raises(StateError, match=r"journey map 7 cannot move retired -> active"):
        check_transition("retired", allowed, "active", "journey map 7")
    for bad in ("", "draft", "draft>active;draft>retired", "draft>active,active", "draft>9x"):
        with pytest.raises(ValidationError, match="invalid transitions spec"):
            transitions(bad)


def test_active_staff_role_wording_preserved(store) -> None:
    from casebridge import intakes
    from casebridge.errors import RuleError
    from casebridge.helpers import active_staff

    staff = intakes.add_staff(
        store, "coordinator", name="Ana Ruiz", role="attorney", languages="en", capacity=20
    )
    with store.write() as conn:
        conn.execute("UPDATE staff SET active = 0 WHERE id = ?", (staff["id"],))
        with pytest.raises(RuleError, match="pain point owner is not an active staff member"):
            active_staff(conn, int(staff["id"]), "pain point owner")
        with pytest.raises(RuleError, match=f"staff {staff['id']} is inactive"):
            active_staff(conn, int(staff["id"]))


def test_actor_code_validates_actor_then_upper_code() -> None:
    from casebridge.helpers import actor_code

    assert actor_code(" coordinator ", " ab-1 ") == ("coordinator", "AB-1")
    assert actor_code("coordinator", "x" * 40, 40)[1] == "X" * 40
    with pytest.raises(ValidationError, match="actor"):
        actor_code("", "AB")
    with pytest.raises(ValidationError, match="code"):
        actor_code("coordinator", "x" * 41, 40)


def test_actor_pair_prologues_preserve_values_and_error_order() -> None:
    from datetime import date

    from casebridge.helpers import actor_choice, actor_date, actor_day, actor_int, actor_text

    assert actor_text(" coordinator ", " Intake ", "name", 20) == ("coordinator", "Intake")
    assert actor_text("coordinator", "x" * 300, "name")[1] == "x" * 300
    assert actor_choice("coordinator", "active", "status", ("draft", "active")) == (
        "coordinator",
        "active",
    )
    assert actor_date("coordinator", "2026-02-03", "held_on") == ("coordinator", date(2026, 2, 3))
    assert actor_day("coordinator", None, "held_on") == ("coordinator", date.today())
    assert actor_day("coordinator", "2026-02-03", "held_on")[1] == date(2026, 2, 3)
    assert actor_int("coordinator", 7, "count", 1, 10) == ("coordinator", 7)
    for call in (
        lambda: actor_text("", "", "name"),
        lambda: actor_choice("", "bogus", "status", ("active",)),
        lambda: actor_date("", "not-a-date", "held_on"),
        lambda: actor_day("", "not-a-date", "held_on"),
        lambda: actor_int("", True, "count", 1, 10),
    ):
        with pytest.raises(ValidationError, match="actor"):
            call()
    with pytest.raises(ValidationError, match="name"):
        actor_text("coordinator", "x" * 21, "name", 20)
    with pytest.raises(ValidationError, match="status"):
        actor_choice("coordinator", "bogus", "status", ("active",))
    with pytest.raises(ValidationError, match="held_on"):
        actor_date("coordinator", "not-a-date", "held_on")
    with pytest.raises(ValidationError, match="count"):
        actor_int("coordinator", 11, "count", 1, 10)


def test_choice_pair_prologues_preserve_values_and_error_order() -> None:
    from casebridge.helpers import (
        actor_choice_note,
        actor_note,
        actor_upper,
        choice_int,
        choice_note,
        int_pair,
    )

    assert actor_choice_note(" coordinator ", "done", "status", ("done", "waived"), " ok ") == (
        "coordinator",
        "done",
        "ok",
    )
    assert actor_choice_note(
        "coordinator", "done", "status", ("done",), None, note_field="evidence"
    ) == ("coordinator", "done", "")
    assert choice_note("good", "quality", ("good", "poor"), " seen ", note_field="detail") == (
        "good",
        "seen",
    )
    assert choice_note("good", "quality", ("good",), "x" * 5, note_max_len=5)[1] == "x" * 5
    assert choice_int("ladder", "kind", ("ladder", "tower"), 90, "interval_days", 1, 1095) == (
        "ladder",
        90,
    )
    assert int_pair(30, "retention_days", 1, 3650, 7, "test_days", 1, 365) == (30, 7)
    assert actor_upper(" coordinator ", " ab-1 ", "tag", 40) == ("coordinator", "AB-1")
    assert actor_note(" coordinator ", " ok ") == ("coordinator", "ok")
    assert actor_note("coordinator", None) == ("coordinator", "")
    # Error precedence matches the hand-written pairs: first field wins.
    for call, field in (
        (lambda: actor_choice_note("", "bogus", "status", ("done",), 5), "actor"),
        (lambda: actor_choice_note("coordinator", "bogus", "status", ("done",), 5), "status"),
        (lambda: choice_note("bogus", "quality", ("good",), 5), "quality"),
        (lambda: choice_int("bogus", "kind", ("ladder",), True, "days", 1, 9), "kind"),
        (lambda: int_pair(0, "retention_days", 1, 9, True, "test_days", 1, 9), "retention_days"),
        (lambda: actor_upper("", "", "tag", 40), "actor"),
        (lambda: actor_note("", 5), "actor"),
    ):
        with pytest.raises(ValidationError, match=field):
            call()
    with pytest.raises(ValidationError, match="evidence"):
        actor_choice_note("coordinator", "done", "status", ("done",), 5, note_field="evidence")
    with pytest.raises(ValidationError, match="note"):
        choice_note("good", "quality", ("good",), "x" * 6, note_max_len=5)
    with pytest.raises(ValidationError, match="days"):
        choice_int("ladder", "kind", ("ladder",), True, "days", 1, 9)
    with pytest.raises(ValidationError, match="test_days"):
        int_pair(3, "retention_days", 1, 9, 10, "test_days", 1, 9)


def test_remaining_pair_prologues_preserve_values_and_error_order() -> None:
    from casebridge.helpers import (
        choice_date,
        choice_pair,
        choice_text,
        date_note,
        date_pair,
        int_choice,
        int_note,
        note_int,
        text_choice,
        text_int,
    )

    assert int_note(5, "count", 1, 10, " ok ", "note") == (5, "ok")
    assert int_note(5, "count", 1, 10, None, "evidence", note_max_len=5) == (5, "")
    assert choice_pair("a", "kind", ("a", "b"), "x", "mode", ("x", "y")) == ("a", "x")
    assert date_pair("2026-01-01", "starts_on", "2026-01-02", "ends_on")[1].isoformat() == (
        "2026-01-02"
    )
    assert text_choice(" Title ", "title", "a", "kind", ("a",)) == ("Title", "a")
    assert text_choice("x" * 5, "title", "a", "kind", ("a",), max_len=5)[0] == "x" * 5
    assert date_note("2026-01-01", "due_on", " ok ", "note")[1] == "ok"
    assert int_choice(5, "count", 1, 10, "a", "kind", ("a",)) == (5, "a")
    assert choice_date("a", "kind", ("a",), "2026-01-01", "starts_on")[0] == "a"
    assert choice_text("a", "kind", ("a",), " Title ", "title") == ("a", "Title")
    assert note_int(" ok ", "note", 5, "count", 1, 10) == ("ok", 5)
    assert text_int(" Title ", "title", 5, "count", 1, 10) == ("Title", 5)
    # Error precedence matches the hand-written pairs: first field wins.
    for call, field in (
        (lambda: int_note(True, "count", 1, 10, 5, "note"), "count"),
        (lambda: choice_pair("z", "kind", ("a",), "z", "mode", ("x",)), "kind"),
        (lambda: date_pair("bad", "starts_on", "bad", "ends_on"), "starts_on"),
        (lambda: text_choice("", "title", "z", "kind", ("a",)), "title"),
        (lambda: date_note("bad", "due_on", 5, "note"), "due_on"),
        (lambda: int_choice(True, "count", 1, 10, "z", "kind", ("a",)), "count"),
        (lambda: choice_date("z", "kind", ("a",), "bad", "starts_on"), "kind"),
        (lambda: choice_text("z", "kind", ("a",), "", "title"), "kind"),
        (lambda: note_int(5, "note", True, "count", 1, 10), "note"),
        (lambda: text_int("", "title", True, "count", 1, 10), "title"),
    ):
        with pytest.raises(ValidationError, match=field):
            call()
    with pytest.raises(ValidationError, match="note"):
        int_note(5, "count", 1, 10, "x" * 6, "note", note_max_len=5)
    with pytest.raises(ValidationError, match="mode"):
        choice_pair("a", "kind", ("a",), "z", "mode", ("x",))
    with pytest.raises(ValidationError, match="ends_on"):
        date_pair("2026-01-01", "starts_on", "bad", "ends_on")


def test_optional_pair_preserves_values_limits_and_error_order() -> None:
    from casebridge.helpers import optional_pair

    assert optional_pair(" ok ", "note", None, "evidence") == ("ok", "")
    assert optional_pair(None, "note", " x ", "evidence", second_max=5) == ("", "x")
    # First field wins when both are invalid, as the hand-written pair did.
    with pytest.raises(ValidationError, match="note"):
        optional_pair(5, "note", 5, "evidence")
    with pytest.raises(ValidationError, match="evidence"):
        optional_pair("ok", "note", "x" * 6, "evidence", second_max=5)
    with pytest.raises(ValidationError, match="note"):
        optional_pair("x" * 6, "note", "ok", "evidence", first_max=5)


def test_check_ref_absent_present_and_dangling(store) -> None:
    check_ref(store.conn, "staff", None)
    with store.write() as conn:
        cur = conn.execute(
            "INSERT INTO staff (name, role, languages, capacity, created_at)"
            " VALUES ('Sam', 'attorney', 'en', 1, '2026-01-01T00:00:00+00:00')"
        )
        staff_id = int(cur.lastrowid or 0)
    check_ref(store.conn, "staff", staff_id)
    with pytest.raises(NotFoundError, match="staff 9999 not found"):
        check_ref(store.conn, "staff", 9999)
    with pytest.raises(ValidationError, match="positive integer"):
        check_ref(store.conn, "staff", True)


def test_fetch_dict_returns_plain_dict_and_keeps_lookup_errors(store) -> None:
    with store.write() as conn:
        cur = conn.execute(
            "INSERT INTO staff (name, role, languages, capacity, created_at)"
            " VALUES ('Sam', 'attorney', 'en', 1, '2026-01-01T00:00:00+00:00')"
        )
        staff_id = int(cur.lastrowid or 0)
        row = fetch_dict(conn, "staff", staff_id)
    assert type(row) is dict
    assert row["name"] == "Sam"
    with pytest.raises(NotFoundError, match="staff 9999 not found"):
        fetch_dict(store.conn, "staff", 9999)
    with pytest.raises(ValidationError, match="positive integer"):
        fetch_dict(store.conn, "staff", True)


def test_row_date_parses_stored_iso_field() -> None:
    from datetime import date

    assert row_date({"held_on": "2026-03-04"}, "held_on") == date(2026, 3, 4)
    with pytest.raises(ValueError):
        row_date({"held_on": "not-a-date"}, "held_on")
    with pytest.raises(KeyError):
        row_date({}, "held_on")


def test_flagged_keeps_truthy_entries_in_order() -> None:
    entries = [{"id": 1, "due": True}, {"id": 2, "due": False}, {"id": 3, "due": 1}]
    assert [e["id"] for e in flagged(entries, "due")] == [1, 3]
    assert flagged([], "due") == []
    with pytest.raises(KeyError):
        flagged([{"id": 1}], "due")


def test_field_sum_and_status_count_match_hand_sums() -> None:
    entries = [
        {"status": "open", "cents": 30},
        {"status": "closed", "cents": "12"},
        {"status": "open", "cents": 8},
    ]
    assert field_sum(entries, "cents") == 50
    assert field_sum([], "cents") == 0
    assert status_count(entries, "open") == 2
    assert status_count(entries, "missing") == 0
    assert status_count([], "open") == 0
    with pytest.raises(KeyError):
        field_sum([{"status": "open"}], "cents")
    with pytest.raises(KeyError):
        status_count([{"cents": 1}], "open")


def test_before_day_compares_stored_iso_date() -> None:
    from datetime import date

    entry = {"due_on": "2026-03-04"}
    assert before_day(entry, "due_on", date(2026, 3, 5)) is True
    assert before_day(entry, "due_on", date(2026, 3, 4)) is False
    assert before_day(entry, "due_on", date(2026, 3, 3)) is False
    with pytest.raises(KeyError):
        before_day({}, "due_on", date(2026, 3, 5))


def test_matching_keeps_equal_entries_in_order() -> None:
    entries = [
        {"id": 1, "phase": "current"},
        {"id": 2, "phase": "upcoming"},
        {"id": 3, "phase": "current"},
    ]
    assert [e["id"] for e in matching(entries, "phase", "current")] == [1, 3]
    assert matching(entries, "phase", "elapsed") == []
    assert matching([], "phase", "current") == []
    with pytest.raises(KeyError):
        matching([{"id": 1}], "phase", "current")


def test_or_stored_prefers_new_text_then_stored() -> None:
    row = {"note": "stored note"}
    assert or_stored("new note", row, "note") == "new note"
    assert or_stored("", row, "note") == "stored note"
    assert or_stored("", {"note": ""}, "note") == ""
    with pytest.raises(KeyError):
        or_stored("", {}, "note")


def test_query_dicts_and_first_row_bind_params(store) -> None:
    with store.write() as conn:
        row = insert_row(
            conn, "coordinator", "journey_maps", "journey.map_created", "name", ("Intake path",)
        )
        rows = query_dicts(
            conn, "SELECT id, name FROM journey_maps WHERE id = ?", (int(row["id"]),)
        )
        assert rows == [{"id": int(row["id"]), "name": "Intake path"}]
        assert query_dicts(conn, "SELECT id FROM journey_maps WHERE id = ?", (-1,)) == []
        hit = first_row(conn, "SELECT name FROM journey_maps WHERE id = ?", (int(row["id"]),))
        assert hit is not None and hit["name"] == "Intake path"
        assert first_row(conn, "SELECT name FROM journey_maps WHERE id = ?", (-1,)) is None
        assert first_row(conn, "SELECT COUNT(*) AS n FROM journey_maps")["n"] == 1


def test_must_row_returns_aggregate_and_refuses_missing(store) -> None:
    with store.write() as conn:
        row = must_row(conn, "SELECT COUNT(*) AS n FROM journey_maps")
        assert row["n"] == 0
        with pytest.raises(LookupError):
            must_row(conn, "SELECT id FROM journey_maps WHERE id = ?", (-1,))


def test_select_count_total_match_hand_comprehensions() -> None:
    entries = [
        {"id": 1, "status": "in_use", "band": "poor", "cents": 30, "due": True, "ref": None},
        {"id": 2, "status": "retired", "band": "good", "cents": 12, "due": False, "ref": "x"},
        {"id": 3, "status": "in_use", "band": "very_poor", "cents": 8, "due": True, "ref": "y"},
        {"id": 4, "status": "in_use", "band": "good", "cents": 5, "due": False, "ref": None},
    ]
    assert [e["id"] for e in select(entries, "status=in_use")] == [1, 3, 4]
    assert [e["id"] for e in select(entries, "status!=retired due")] == [1, 3]
    assert [e["id"] for e in select(entries, "band=poor|very_poor")] == [1, 3]
    assert [e["id"] for e in select(entries, "ref=~")] == [1, 4]
    assert [e["id"] for e in select(entries, "ref!=~ !due")] == [2]
    assert [e["id"] for e in select(entries, "cents=12")] == [2]
    assert count(entries, "status=in_use") == 3
    assert count(entries) == 4
    assert count([], "status=in_use") == 0
    assert total(entries, "cents") == 55
    assert total(entries, "cents", "status!=retired") == 43
    assert lengths(open=[1, 2], closed=[]) == {"open": 2, "closed": 0}
    with pytest.raises(KeyError):
        select([{"id": 1}], "status=in_use")
    for bad in ("", "status=", "=in_use", "status!=a|b", "status==in_use", "!status=x"):
        with pytest.raises(ValidationError):
            select(entries, bad)
    with pytest.raises(ValidationError):
        total(entries, "not a field")


def test_require_order_matches_hand_guards() -> None:
    from datetime import date, datetime, timezone

    require_order(date(2026, 3, 5), date(2026, 3, 4), "must be after", strict=True)
    require_order(date(2026, 3, 4), date(2026, 3, 4), "cannot be before")
    require_order(None, date(2026, 3, 4), "skipped")
    require_order(date(2026, 3, 4), "", "skipped")
    require_order("2026-03-05", date(2026, 3, 4), "stored string")
    require_order(14, 0, "numeric targets")
    require_order(14, 7, "numeric targets")
    with pytest.raises(ValidationError, match="numeric targets"):
        require_order(3, 7, "numeric targets")
    with pytest.raises(ValidationError, match="must be after"):
        require_order(date(2026, 3, 4), date(2026, 3, 4), "must be after", strict=True)
    with pytest.raises(RuleError, match="cannot be before"):
        require_order(date(2026, 3, 3), date(2026, 3, 4), "cannot be before", error=RuleError)
    early = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
    late = datetime(2026, 3, 4, 13, tzinfo=timezone.utc)
    require_order(late, early, "must be after", strict=True)
    with pytest.raises(ValidationError):
        require_order(early, late, "must be after", strict=True)


def test_parent_fields_and_unique_code(clinic) -> None:
    from casebridge import coshh

    store = clinic["store"]
    attorney = clinic["attorney"]
    with store.write() as conn:
        entry = {"staff_id": int(attorney["id"])}
        parent_fields(conn, entry, "staff", "staff_id", "name>staff_name role>staff_role")
        assert entry == {
            "staff_id": int(attorney["id"]),
            "staff_name": attorney["name"],
            "staff_role": attorney["role"],
        }
        with pytest.raises(ValidationError):
            parent_fields(conn, entry, "staff", "staff_id", "name>")
        with pytest.raises(NotFoundError):
            parent_fields(conn, {"staff_id": 9999}, "staff", "staff_id", "name")
        require_unique_code(conn, "chemicals", "CHEM-1", "chemical")
    coshh.add_chemical(store, "coordinator", code="CHEM-1")
    with store.write() as conn:
        with pytest.raises(RuleError, match="chemical CHEM-1 already exists"):
            require_unique_code(conn, "chemicals", "CHEM-1", "chemical")
        with pytest.raises(ValidationError):
            require_unique_code(conn, "no_such_table", "X", "thing")


def test_add_names_declared_parents_optional_and_malformed(clinic) -> None:
    from tests.conftest import make_person

    store = clinic["store"]
    person = make_person(store, name="Sam Lee")
    entry = {
        "staff_id": int(clinic["attorney"]["id"]),
        "buddy_staff_id": None,
        "person_id": int(person["id"]),
    }
    with store.write() as conn:
        add_names(
            conn,
            entry,
            "staff_name=staff:staff_id buddy_name=staff:buddy_staff_id?"
            " person_name=persons:person_id:full_name",
        )
        assert entry == {
            "staff_id": int(clinic["attorney"]["id"]),
            "buddy_staff_id": None,
            "person_id": int(person["id"]),
            "staff_name": "Ana Ruiz",
            "buddy_name": None,
            "person_name": "Sam Lee",
        }
        assert list(entry)[-3:] == ["staff_name", "buddy_name", "person_name"]
        with pytest.raises(NotFoundError):
            add_names(conn, {"staff_id": 9999}, "staff_name=staff:staff_id")
        for bad in (
            "",
            "staff_name",
            "staff_name=staff",
            "staff_name=no_such:staff_id",
            "staff-name=staff:staff_id",
            "staff_name=staff:staff-id",
            "staff_name=staff:staff_id:full-name",
            "staff_name=staff:staff_id staff_name=staff:staff_id",
            "staff_name=staff:staff_id:full_name:extra",
            "staff_name=staff:staff_id:",
            "staff_name=staff:staff_id?:",
        ):
            untouched = {"staff_id": int(clinic["attorney"]["id"])}
            with pytest.raises(ValidationError):
                add_names(conn, untouched, bad)
            assert untouched == {"staff_id": int(clinic["attorney"]["id"])}


def test_child_rows_and_count_declared_specs(clinic) -> None:
    from casebridge import petty_cash

    store = clinic["store"]
    custodian = int(clinic["attorney"]["id"])
    first = petty_cash.add_float(
        store, "coordinator", code="PF-1", custodian_staff_id=custodian, limit_cents=1000
    )
    second = petty_cash.add_float(
        store, "coordinator", code="PF-2", custodian_staff_id=custodian, limit_cents=1000
    )
    with store.write() as conn:
        for float_id, occurred, description in (
            (int(first["id"]), "2026-01-02", "second"),
            (int(second["id"]), "2026-01-01", "other"),
            (int(first["id"]), "2026-01-01", "first"),
        ):
            insert_fields(
                conn,
                "petty_transactions",
                float_id=float_id,
                occurred_on=occurred,
                description=description,
            )
        rows = child_rows(conn, "petty_transactions|float_id|occurred_on, id", int(first["id"]))
        assert [r["description"] for r in rows] == ["first", "second"]
        assert rows == select_rows(
            conn,
            "petty_transactions WHERE float_id = ? ORDER BY occurred_on, id",
            (int(first["id"]),),
        )
        coalesced = child_rows(
            conn,
            "petty_transactions|float_id|COALESCE(occurred_on, '9999-12-31'), id",
            int(first["id"]),
        )
        assert [r["description"] for r in coalesced] == ["first", "second"]
        assert child_count(conn, "petty_transactions|float_id", int(first["id"])) == 2
        assert child_count(conn, "petty_transactions|float_id", 99) == 0
        for bad in (
            "petty_transactions|float_id",
            "no_such|float_id|id",
            "petty_transactions|float-id|id",
            "petty_transactions|float_id|id; DROP TABLE petty_transactions",
            "petty_transactions|float_id|id DESC, (SELECT 1)",
            "petty_transactions|float_id|",
        ):
            with pytest.raises(ValidationError):
                child_rows(conn, bad, int(first["id"]))
        for bad in (
            "petty_transactions",
            "no_such|float_id",
            "petty_transactions|float-id",
            "a|b|c",
        ):
            with pytest.raises(ValidationError):
                child_count(conn, bad, int(first["id"]))


def test_update_fields_conditional_keep_values(store) -> None:
    with store.write() as conn:
        row_id = insert_fields(
            conn, "journey_maps", name="Intake path", status="draft", persona="first"
        )
        # Empty text, None and a non-matching word keep stored values.
        update_fields(
            conn,
            "journey_maps",
            row_id,
            persona=keep_empty(""),
            status=keep_none(None),
            name=keep_unless("Renamed", "draft", "active"),
        )
        row = fetch_dict(conn, "journey_maps", row_id)
        assert (row["persona"], row["status"], row["name"]) == ("first", "draft", "Intake path")
        # Declared replacements apply exactly as the CASE/COALESCE did.
        update_fields(
            conn,
            "journey_maps",
            row_id,
            persona=keep_empty("second"),
            status=keep_none("active"),
            name=keep_unless("Renamed", "active", "active"),
        )
        row = fetch_dict(conn, "journey_maps", row_id)
        assert (row["persona"], row["status"], row["name"]) == ("second", "active", "Renamed")


def test_fetch_status_and_require_active(store) -> None:
    with store.write() as conn:
        row_id = insert_fields(conn, "journey_maps", name="Intake", status="draft")
        row = fetch_status(conn, "journey_maps", row_id, "draft|active", "journey map")
        assert row["status"] == "draft"
        with pytest.raises(StateError, match="journey map .* is draft; cannot publish"):
            fetch_status(conn, "journey_maps", row_id, "active", "journey map", "; cannot publish")
        for bad in ("", "draft|", "draft status", "draft|active;DROP"):
            with pytest.raises(ValidationError):
                fetch_status(conn, "journey_maps", row_id, bad, "journey map")
        cur = conn.execute(
            "INSERT INTO staff (name, role, languages, capacity, active, created_at)"
            " VALUES ('Amina', 'attorney', 'en', 1, 0, '2026-01-01T00:00:00+00:00')"
        )
        staff_id = int(cur.lastrowid or 0)
        staff = fetch_dict(conn, "staff", staff_id)
        with pytest.raises(RuleError, match="staff .* is inactive"):
            require_active(staff, "staff", staff_id)
        with pytest.raises(StateError, match="staff .* is inactive"):
            require_active(staff, "staff", staff_id, state=True)
        conn.execute("UPDATE staff SET active = 1 WHERE id = ?", (staff_id,))
        require_active(fetch_dict(conn, "staff", staff_id), "staff", staff_id)


def test_require_status_allowed_refused_and_malformed(store) -> None:
    with store.write() as conn:
        row_id = insert_fields(conn, "journey_maps", name="Intake", status="draft")
        row = fetch_dict(conn, "journey_maps", row_id)
        require_status(row, "draft|active", StateError, "unreachable")
        require_status(row, "!retired|closed", StateError, "unreachable")
        with pytest.raises(StateError, match="only active maps publish"):
            require_status(row, "active", StateError, "only active maps publish")
        with pytest.raises(RuleError, match="draft maps cannot be archived"):
            require_status(row, "!draft", RuleError, "draft maps cannot be archived")
        for bad in ("", "!", "draft|", "draft status", "!draft;DROP"):
            with pytest.raises(ValidationError):
                require_status(row, bad, StateError, "unreachable")


def test_writers_bind_date_values_as_iso_text(store) -> None:
    from datetime import date, datetime, timezone

    with store.write() as conn:
        row_id = insert_audited(
            conn,
            "coordinator",
            "journey_maps",
            "journey.map_created",
            name="Dated",
            review_on=date(2027, 1, 15),
            audit_detail=date(2027, 1, 15),
        )
        update_fields(
            conn,
            "journey_maps",
            row_id,
            last_reviewed_on=keep_none(date(2026, 12, 28)),
            review_on=keep_unless(date(2027, 2, 1), "active", "active"),
        )
        update_fields(
            conn, "journey_maps", row_id, review_on=datetime(2027, 3, 1, 9, 30, tzinfo=timezone.utc)
        )
        row = fetch_dict(conn, "journey_maps", row_id)
    assert row["last_reviewed_on"] == "2026-12-28"
    assert row["review_on"] == "2027-03-01T09:30:00+00:00"
    entries = list_audit(store, entity="journey_maps")
    assert entries[0]["detail"] == "2027-01-15"
