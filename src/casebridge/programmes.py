"""Clinic programmes: the units grants and volunteer hours attach to."""

from . import entries, helpers, history, listing, validation
from .errors import RuleError, StateError, ValidationError
from .store import Store


def programme_detail(conn: entries.Conn, programme_id: int) -> entries.Record:
    programme = helpers.row_dict(helpers.get_row(conn, "programmes", programme_id))
    grants = conn.execute(
        "SELECT status, COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS cents"
        " FROM grants WHERE programme_id = ? GROUP BY status",
        (programme_id,),
    ).fetchall()
    programme["grants_by_status"] = {r["status"]: int(r["n"]) for r in grants}
    awarded_by_currency: dict[str, int] = {}
    for row in conn.execute(
        "SELECT currency, status, COALESCE(SUM(amount_cents),0) AS cents"
        " FROM grants WHERE programme_id = ? GROUP BY currency, status",
        (programme_id,),
    ).fetchall():
        if row["status"] in ("awarded", "active", "closed"):
            awarded_by_currency[row["currency"]] = awarded_by_currency.get(
                row["currency"], 0
            ) + int(row["cents"])
    spent_by_currency = {
        row["currency"]: int(row["cents"])
        for row in conn.execute(
            "SELECT g.currency AS currency, COALESCE(SUM(e.amount_cents), 0) AS cents"
            " FROM grant_expenses e JOIN grants g ON g.id = e.grant_id"
            " WHERE g.programme_id = ? AND e.voided = 0 GROUP BY g.currency",
            (programme_id,),
        ).fetchall()
    }
    currencies = sorted(set(awarded_by_currency) | set(spent_by_currency))
    mixed = len(currencies) > 1
    # Every currency appears in every total, zeros included: a grant
    # with nothing spent yet must still show its currency as 0 spent,
    # not vanish from the spent total.
    programme["awarded_by_currency"] = {
        currency: awarded_by_currency.get(currency, 0) for currency in currencies
    }
    programme["spent_by_currency"] = {
        currency: spent_by_currency.get(currency, 0) for currency in currencies
    }
    programme["remaining_by_currency"] = {
        currency: awarded_by_currency.get(currency, 0) - spent_by_currency.get(currency, 0)
        for currency in currencies
    }
    programme["currencies_mixed"] = mixed
    # A single combined total would add unlike currencies (100 EGP + 100 USD
    # is not 200 of anything), so it exists only for one currency.
    programme["awarded_cents"] = None if mixed else sum(awarded_by_currency.values())
    programme["spent_cents"] = None if mixed else sum(spent_by_currency.values())
    programme["remaining_cents"] = (
        None if mixed else programme["awarded_cents"] - programme["spent_cents"]
    )
    programme["volunteer_minutes"] = helpers.sum_rows(
        conn, "minutes", "volunteer_hours WHERE programme_id = ?", (programme_id,)
    )
    return programme


def add_programme(
    store: Store,
    actor: str,
    *,
    name: str,
    issue_area: entries.OptText = None,
    description: str = "",
) -> entries.Record:
    actor, name = helpers.actor_text(actor, name, "name")
    description = validation.optional_text(description, "description")
    if issue_area is not None:
        issue_area = validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
    with store.write() as conn:
        existing = conn.execute(
            "SELECT id FROM programmes WHERE normalized_name = ?",
            (validation.normalize_name(name),),
        ).fetchone()
        if existing:
            raise RuleError(f"programme '{name}' already exists (id {existing['id']})")
        programme_id = helpers.insert_fields(
            conn,
            "programmes",
            "name normalized_name issue_area description",
            (name, validation.normalize_name(name), issue_area, description),
        )
        helpers.audit(conn, actor, "programme.add", "programmes", programme_id, name)
        return programme_detail(conn, programme_id)


list_programmes = listing.detail_lister(
    "programmes|name, id|include_inactive:bool=False",
    programme_detail,
    "unless:include_inactive:active = 1",
)


def get_programme(store: Store, programme_id: int) -> entries.Record:
    return programme_detail(store.conn, programme_id)


def deactivate_programme(store: Store, actor: str, programme_id: int) -> entries.Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        programme = helpers.get_row(conn, "programmes", programme_id)
        if not programme["active"]:
            raise StateError(f"programme {programme_id} is already inactive")
        open_grants = helpers.row_count(
            conn,
            "grants WHERE programme_id = ? AND status IN ('applied', 'awarded', 'active')",
            (programme_id,),
        )
        if open_grants:
            raise RuleError(
                f"programme {programme_id} has {open_grants} open grant(s); close them first"
            )
        history.remember(conn, "programmes", programme)
        helpers.update_fields(conn, "programmes", programme_id, "active", (0,))
        helpers.audit(conn, actor, "programme.deactivate", "programmes", programme_id)
        return programme_detail(conn, programme_id)


def update_programme(
    store: Store,
    actor: str,
    programme_id: int,
    *,
    issue_area: entries.OptText = None,
    description: entries.OptText = None,
) -> entries.Record:
    actor = helpers.require_actor(actor)
    if issue_area is None and description is None:
        raise ValidationError("nothing to update")
    with store.write() as conn:
        programme = helpers.get_row(conn, "programmes", programme_id)
        if not programme["active"]:
            raise StateError(f"programme {programme_id} is inactive")
        new_issue = (
            validation.require_choice(issue_area, "issue_area", validation.ISSUE_AREAS)
            if issue_area is not None
            else programme["issue_area"]
        )
        new_description = (
            validation.optional_text(description, "description")
            if description is not None
            else programme["description"]
        )
        history.remember(conn, "programmes", programme)
        helpers.update_fields(
            conn, "programmes", programme_id, "issue_area description", (new_issue, new_description)
        )
        helpers.audit(conn, actor, "programme.update", "programmes", programme_id)
        return programme_detail(conn, programme_id)
