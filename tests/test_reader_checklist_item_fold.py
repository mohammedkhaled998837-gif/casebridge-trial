"""A checklist item added twice under a non-ASCII case change is one
item, not two.

Hand count: template starts with 1 item ("Évidence"). Adding
"évidence" must be refused by name and leave 1 item; adding the
genuinely different "Lease" then leaves 2. Before the fix SQLite
lower() folded ASCII only, so the duplicate landed and applying the
template would duplicate the document on every matter.
"""

import pytest
from conftest import ACTOR

from casebridge import checklists
from casebridge.errors import RuleError


def test_add_template_item_refuses_folded_duplicate(clinic):
    store = clinic["store"]
    template = checklists.create_template(
        store, ACTOR, name="Housing fold", issue_area="housing", items=["Évidence"]
    )
    assert template["item_count"] == 1
    with pytest.raises(RuleError, match="already on template"):
        checklists.add_template_item(store, ACTOR, template["id"], name="évidence")
    assert checklists.get_template(store, template["id"])["item_count"] == 1
    added = checklists.add_template_item(store, ACTOR, template["id"], name="Lease")
    assert added["name"] == "Lease"
    assert checklists.get_template(store, template["id"])["item_count"] == 2
