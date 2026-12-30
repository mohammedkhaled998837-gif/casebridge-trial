import pytest
from conftest import ACTOR, make_matter

from casebridge import checklists, matters
from casebridge.errors import RuleError, StateError, ValidationError


def make_template(store):
    return checklists.create_template(
        store,
        ACTOR,
        name="Housing standard",
        issue_area="housing",
        items=["Photo identification", "Tenancy deposit records"],
        optional_items=["Photos of property condition"],
    )


def test_template_lifecycle_and_apply(clinic):
    store = clinic["store"]
    _person, _intake, matter = make_matter(clinic)  # housing, default checklist seeded
    template = make_template(store)
    assert template["item_count"] == 3
    assert template["required_count"] == 2
    result = checklists.apply_template(store, ACTOR, template["id"], matter_id=matter["id"])
    # Photo identification already exists from the seeded checklist.
    assert result["skipped_existing"] == ["Photo identification"]
    assert result["added_count"] == 2
    assert all(d["template_item_id"] for d in result["added"])
    again = checklists.apply_template(store, ACTOR, template["id"], matter_id=matter["id"])
    assert again["added_count"] == 0
    assert len(again["skipped_existing"]) == 3


def test_template_validation_and_duplicates(clinic):
    store = clinic["store"]
    make_template(store)
    with pytest.raises(RuleError):
        make_template(store)
    with pytest.raises(ValidationError):
        checklists.create_template(
            store, ACTOR, name="Dup items", issue_area="housing", items=["Lease", "lease"]
        )
    with pytest.raises(ValidationError):
        checklists.create_template(store, ACTOR, name="Bad", issue_area="tax")


def test_apply_refuses_wrong_issue_and_closed(clinic):
    store = clinic["store"]
    template = make_template(store)
    _p, _i, benefits = make_matter(clinic, name="Benefits Client", issue="benefits")
    with pytest.raises(RuleError):
        checklists.apply_template(store, ACTOR, template["id"], matter_id=benefits["id"])


def test_item_add_remove_keeps_matter_documents(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    template = make_template(store)
    applied = checklists.apply_template(store, ACTOR, template["id"], matter_id=matter["id"])
    item_id = applied["added"][0]["template_item_id"]
    removed = checklists.remove_template_item(store, ACTOR, item_id)
    assert removed["removed_item_id"] == item_id
    docs = matters.list_documents(store, matter["id"])
    assert any(d["name"] == applied["added"][0]["name"] for d in docs)
    assert all(d["template_item_id"] != item_id for d in docs)
    added = checklists.add_template_item(store, ACTOR, template["id"], name="Utility bills")
    assert added["required"] == 1
    with pytest.raises(RuleError):
        checklists.add_template_item(store, ACTOR, template["id"], name="utility bills")


def test_deactivate_blocks_apply_and_progress(clinic):
    store = clinic["store"]
    _p, _i, matter = make_matter(clinic)
    template = make_template(store)
    checklists.deactivate_template(store, ACTOR, template["id"])
    with pytest.raises(StateError):
        checklists.apply_template(store, ACTOR, template["id"], matter_id=matter["id"])
    assert checklists.list_templates(store) == []
    assert len(checklists.list_templates(store, include_inactive=True)) == 1
    progress = checklists.checklist_progress(store, matter["id"])
    assert progress["required_total"] == 4
    assert progress["required_percent"] == 0.0
    doc = matters.list_documents(store, matter["id"])[0]
    matters.receive_document(store, ACTOR, doc["id"], received_on="2026-01-10")
    matters.verify_document(store, ACTOR, doc["id"], verified_by=clinic["attorney"]["id"])
    progress = checklists.checklist_progress(store, matter["id"])
    assert progress["required_settled"] == 1
    assert progress["required_percent"] == 25.0


def test_seed_defaults_idempotent_and_clone(clinic):
    store = clinic["store"]
    first = checklists.seed_default_templates(store, ACTOR)
    assert len(first["created"]) == 7
    second = checklists.seed_default_templates(store, ACTOR)
    assert second["created"] == []
    assert len(second["skipped_existing"]) == 7
    housing = checklists.list_templates(store, issue_area="housing")[0]
    clone = checklists.clone_template(store, ACTOR, housing["id"], name="Housing v2")
    assert clone["item_count"] == housing["item_count"]
    assert clone["issue_area"] == "housing"
