"""Document checklist templates per matter type (issue area).

Clinics define their own administrative checklists once and apply
them to matters, instead of re-typing the same document list. A
template belongs to one issue area; applying it to a matter of a
different area is refused, documents already on the checklist are
skipped and reported (never duplicated), and each added document
remembers the template item it came from. Templates are prompts for
staff to adapt to the clinic's own criteria — not advice about what
any case legally requires.
"""

from . import entries, helpers, listing, validation
from .audit_tail import audited
from .errors import RuleError, StateError, ValidationError
from .matters import CHECKLISTS
from .store import Store


def template_detail(conn: entries.Conn, template_id: int) -> entries.Record:
    template = helpers.row_dict(helpers.get_row(conn, "checklist_templates", template_id))
    template["items"] = helpers.select_rows(
        conn,
        "checklist_template_items WHERE template_id = ? ORDER BY sort_order, id",
        (template_id,),
    )
    template["item_count"] = len(template["items"])
    template["required_count"] = sum(1 for i in template["items"] if i["required"])
    return template


def create_template(
    store: Store,
    actor: str,
    *,
    name: str,
    issue_area: str,
    description: str = "",
    items: list[str] | None = None,
    optional_items: list[str] | None = None,
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    description = validation.optional_text(description, "description")
    required_items = [validation.require_text(i, "item") for i in items or []]
    optional = [validation.require_text(i, "optional_item") for i in optional_items or []]
    folded = [validation.normalize_name(i) for i in required_items + optional]
    if len(set(folded)) != len(folded):
        raise ValidationError("template items must not repeat")
    with store.write() as conn:
        existing = conn.execute(
            "SELECT id FROM checklist_templates WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        ).fetchone()
        if existing:
            raise RuleError(f"checklist template '{name}' already exists (id {existing['id']})")
        cur = conn.execute(
            "INSERT INTO checklist_templates (name, normalized_name, issue_area, description,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                name,
                validation.normalize_name(name),
                issue_area,
                description,
                helpers.now_iso(),
                helpers.now_iso(),
            ),
        )
        template_id = helpers.last_id(cur)
        order = 0
        for item_name, required in [(i, 1) for i in required_items] + [(i, 0) for i in optional]:
            order += 1
            conn.execute(
                "INSERT INTO checklist_template_items"
                " (template_id, name, required, sort_order, created_at) VALUES (?, ?, ?, ?, ?)",
                (template_id, item_name, required, order, helpers.now_iso()),
            )
        return audited(
            conn,
            actor,
            "checklist_template.create",
            "checklist_templates",
            template_id,
            template_detail,
            name,
        )


list_templates = listing.detail_lister(
    "checklist_templates|issue_area, name, id|issue_area:str? include_inactive:bool=False",
    template_detail,
    ("unless:include_inactive:active = 1;choice:issue_area", validation.ISSUE_AREAS),
)


def get_template(store: Store, template_id: int) -> entries.Record:
    return template_detail(store.conn, template_id)


def _require_active_template(conn: entries.Conn, template_id: int) -> entries.Row:
    template = helpers.get_row(conn, "checklist_templates", template_id)
    if not template["active"]:
        raise StateError(f"checklist template {template_id} is inactive")
    return template


def add_template_item(
    store: Store,
    actor: str,
    template_id: int,
    *,
    name: str,
    required: bool = True,
    sort_order: int | None = None,
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    with store.write() as conn:
        _require_active_template(conn, template_id)
        # Folded in Python, as create_template folds: SQLite lower()
        # folds ASCII only, so "Évidence" and "évidence" would both
        # land on one template and duplicate on every matter.
        folded = validation.normalize_name(name)
        existing = any(
            validation.normalize_name(row["name"]) == folded
            for row in conn.execute(
                "SELECT name FROM checklist_template_items WHERE template_id = ?", (template_id,)
            )
        )
        if existing:
            raise RuleError(f"item '{name}' is already on template {template_id}")
        if sort_order is None:
            sort_order = int(
                conn.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM checklist_template_items"
                    " WHERE template_id = ?",
                    (template_id,),
                ).fetchone()[0]
            )
        cur = conn.execute(
            "INSERT INTO checklist_template_items"
            " (template_id, name, required, sort_order, created_at) VALUES (?, ?, ?, ?, ?)",
            (template_id, name, 1 if required else 0, sort_order, helpers.now_iso()),
        )
        item_id = helpers.last_id(cur)
        conn.execute(
            "UPDATE checklist_templates SET updated_at = ? WHERE id = ?",
            (helpers.now_iso(), template_id),
        )
        helpers.audit(
            conn, actor, "checklist_template.add_item", "checklist_templates", template_id, name
        )
        return helpers.row_dict(helpers.get_row(conn, "checklist_template_items", item_id))


def remove_template_item(store: Store, actor: str, item_id: int) -> entries.Record:
    """Remove an item; documents already created from it keep history.

    Their ``template_item_id`` is cleared rather than deleting matter
    documents, so a checklist already in use never loses rows.
    """
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        item = helpers.get_row(conn, "checklist_template_items", item_id)
        _require_active_template(conn, helpers.row_int(item, "template_id"))
        conn.execute(
            "UPDATE documents SET template_item_id = NULL WHERE template_item_id = ?", (item_id,)
        )
        conn.execute("DELETE FROM checklist_template_items WHERE id = ?", (item_id,))
        helpers.audit(
            conn,
            actor,
            "checklist_template.remove_item",
            "checklist_templates",
            helpers.row_int(item, "template_id"),
            item["name"],
        )
        return {"removed_item_id": item_id, "name": item["name"]}


def deactivate_template(store: Store, actor: str, template_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        _require_active_template(conn, template_id)
        helpers.update_fields(conn, "checklist_templates", template_id, active=0)
        return audited(
            conn,
            actor,
            "checklist_template.deactivate",
            "checklist_templates",
            template_id,
            template_detail,
        )


def apply_template(store: Store, actor: str, template_id: int, *, matter_id: int) -> entries.Record:
    """Add a template's missing documents to a matter's checklist."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        template = _require_active_template(conn, template_id)
        matter = helpers.get_row(conn, "matters", matter_id)
        if matter["status"] == "closed":
            raise StateError(f"matter {matter_id} is closed; cannot apply checklists")
        if matter["issue_area"] != template["issue_area"]:
            raise RuleError(
                f"template is for {template['issue_area']} matters;"
                f" matter {matter_id} is {matter['issue_area']}"
            )
        existing = {
            validation.normalize_name(row["name"])
            for row in conn.execute("SELECT name FROM documents WHERE matter_id = ?", (matter_id,))
        }
        added: list[entries.Record] = []
        skipped: entries.StrList = []
        for item in conn.execute(
            "SELECT * FROM checklist_template_items WHERE template_id = ? ORDER BY sort_order, id",
            (template_id,),
        ):
            if validation.normalize_name(item["name"]) in existing:
                skipped.append(item["name"])
                continue
            cur = conn.execute(
                "INSERT INTO documents"
                " (matter_id, name, required, status, template_item_id, created_at)"
                " VALUES (?, ?, ?, 'needed', ?, ?)",
                (matter_id, item["name"], item["required"], item["id"], helpers.now_iso()),
            )
            added.append(helpers.row_dict(helpers.get_row(conn, "documents", helpers.last_id(cur))))
            # A legacy template may already hold a folded duplicate;
            # it must not create a second document on this matter.
            existing.add(validation.normalize_name(item["name"]))
        helpers.audit(
            conn,
            actor,
            "checklist_template.apply",
            "matters",
            matter_id,
            f"template={template_id} added={len(added)} skipped={len(skipped)}",
        )
        return {
            "template_id": template_id,
            "matter_id": matter_id,
            "added": added,
            "added_count": len(added),
            "skipped_existing": skipped,
        }


def checklist_progress(store: Store, matter_id: int) -> entries.Record:
    """Completion view of one matter's checklist."""
    helpers.get_row(store.conn, "matters", matter_id)
    rows = store.conn.execute(
        "SELECT status, required, COUNT(*) AS n FROM documents WHERE matter_id = ?"
        " GROUP BY status, required",
        (matter_id,),
    ).fetchall()
    by_status: entries.Counts = {}
    required_total = required_settled = 0
    for row in rows:
        by_status[row["status"]] = by_status.get(row["status"], 0) + helpers.row_int(row, "n")
        if row["required"]:
            required_total += helpers.row_int(row, "n")
            if row["status"] in ("verified", "waived", "not_applicable"):
                required_settled += helpers.row_int(row, "n")
    return {
        "matter_id": matter_id,
        "by_status": by_status,
        "required_total": required_total,
        "required_settled": required_settled,
        "required_percent": entries.percent(
            required_settled, required_total, digits=1, empty=100.0
        ),
        "complete": required_settled == required_total,
    }


def seed_default_templates(store: Store, actor: str) -> entries.Record:
    """Create one template per issue area from the built-in checklists.

    Idempotent: areas whose default template already exists are
    reported as skipped, so clinics can run this after upgrading and
    then edit the templates to their own criteria.
    """
    actor = helpers.require_actor(actor)
    created: entries.StrList = []
    skipped: entries.StrList = []
    for issue_area, items in CHECKLISTS.items():
        name = f"{issue_area.capitalize()} default"
        exists = store.conn.execute(
            "SELECT id FROM checklist_templates WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        ).fetchone()
        if exists:
            skipped.append(name)
            continue
        create_template(store, actor, name=name, issue_area=issue_area, items=list(items))
        created.append(name)
    return {"created": created, "skipped_existing": skipped}


def clone_template(store: Store, actor: str, template_id: int, *, name: str) -> entries.Record:
    """Copy a template (active or retired) under a new name."""
    actor = helpers.require_actor(actor)
    source = template_detail(store.conn, template_id)
    return create_template(
        store,
        actor,
        name=name,
        issue_area=source["issue_area"],
        description=source["description"],
        items=[i["name"] for i in source["items"] if i["required"]],
        optional_items=[i["name"] for i in source["items"] if not i["required"]],
    )
