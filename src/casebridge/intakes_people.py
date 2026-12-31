"""Staff, interpreters and persons (split from intakes)."""

from . import helpers, history, listing, validation
from .audit_tail import audit_row
from .entries import Conn, OptText, Record, Row
from .errors import RuleError
from .intakes_conflicts import _conflict_hits, _conflict_state, _near_name
from .settings import UserChoiceSettings
from .store import Store


def _duplicate_name_id(
    conn: Conn, table: str, name: str, *, role: str | None = None, exclude_id: int = 0
) -> int | None:
    """Id of an active row whose name folds to the same key, or None.

    Both sides go through normalize_name: comparing SQL lower(name) to a
    Python-folded key let accented variants (María Díaz / Maria Diaz)
    register twice."""
    folded = validation.normalize_name(name)
    sql = f"SELECT id, name FROM {table} WHERE active = 1 AND id != ?"
    params: list[object] = [exclude_id]
    if role is not None:
        sql += " AND role = ?"
        params.append(role)
    for row in conn.execute(sql, params).fetchall():
        if validation.normalize_name(row["name"]) == folded:
            return int(row["id"])
    return None


def add_staff(
    store: Store, actor: str, *, name: str, role: str, languages: object, capacity: int
) -> Record:
    actor, name = helpers.actor_text(actor, name, "name")
    role = validation.require_choice(role, "role", validation.STAFF_ROLES)
    langs = validation.parse_languages(languages)
    capacity = validation.require_int(capacity, "capacity", minimum=1, maximum=500)
    with store.write() as conn:
        dup = _duplicate_name_id(conn, "staff", name, role=role)
        if dup:
            raise RuleError(f"staff {name} ({role}) already exists as staff {dup}")
        cur = conn.execute(
            "INSERT INTO staff (name, role, languages, capacity, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (name, role, ",".join(langs), capacity, helpers.now_iso()),
        )
        staff_id = helpers.last_id(cur)
        return audit_row(conn, actor, "staff.add", "staff", staff_id, f"{name} ({role})")


list_staff = listing.row_lister(
    "staff|name, id|active_only:bool=True", "*", "unless:not:active_only:active = 1"
)


def deactivate_staff(store: Store, actor: str, staff_id: int) -> Record:
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        helpers.get_row(conn, "staff", staff_id)
        open_matters = conn.execute(
            "SELECT COUNT(*) FROM matters WHERE lead_staff_id = ? AND status != 'closed'",
            (staff_id,),
        ).fetchone()[0]
        if open_matters:
            raise RuleError(
                f"staff {staff_id} still leads {open_matters} open matter(s); reassign first"
            )
        conn.execute("UPDATE staff SET active = 0 WHERE id = ?", (staff_id,))
        return audit_row(conn, actor, "staff.deactivate", "staff", staff_id)


def add_interpreter(
    store: Store,
    actor: str,
    *,
    name: str,
    languages: object,
    modes: object = "in_person,phone,video",
) -> Record:
    actor, name = helpers.actor_text(actor, name, "name")
    langs = validation.parse_languages(languages)
    if isinstance(modes, str):
        mode_list = [m.strip() for m in modes.split(",") if m.strip()]
    elif isinstance(modes, list):
        mode_list = modes
    else:
        mode_list = []
    if not mode_list:
        raise RuleError("interpreter must support at least one mode")
    for mode in mode_list:
        validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
    with store.write() as conn:
        dup = _duplicate_name_id(conn, "interpreters", name)
        if dup:
            raise RuleError(f"interpreter {name} already exists as interpreter {dup}")
        cur = conn.execute(
            "INSERT INTO interpreters (name, languages, modes, created_at) VALUES (?, ?, ?, ?)",
            (name, ",".join(langs), ",".join(sorted(set(mode_list))), helpers.now_iso()),
        )
        interp_id = helpers.last_id(cur)
        return audit_row(conn, actor, "interpreter.add", "interpreters", interp_id, name)


def list_interpreters(store: Store, *, language: OptText = None) -> list[Record]:
    rows = listing.row_list(store, "interpreters|name, id", "*", (("fixed", "active = 1"),))
    if language is not None:
        lang = validation.require_language(language)
        rows = [r for r in rows if lang in r["languages"].split(",")]
    return rows


def add_person(
    store: Store,
    actor: str,
    *,
    full_name: str,
    language: str,
    household_size: int,
    monthly_income_cents: int,
    contact: str = "",
) -> Record:
    actor, full_name = helpers.actor_text(actor, full_name, "full_name")
    language = validation.require_language(language)
    household_size = validation.require_int(household_size, "household_size", minimum=1, maximum=30)
    income = validation.require_int(monthly_income_cents, "monthly_income_cents", 0, 100_000_000)
    contact = validation.optional_text(contact, "contact", max_len=200)
    with store.write() as conn:
        cur = conn.execute(
            "INSERT INTO persons (full_name, normalized_name, language, contact,"
            " household_size, monthly_income_cents, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                full_name,
                validation.normalize_name(full_name),
                language,
                contact,
                household_size,
                income,
                helpers.now_iso(),
            ),
        )
        person_id = helpers.last_id(cur)
        return audit_row(conn, actor, "person.add", "persons", person_id, full_name)


def _recheck_conflict_after_rename(
    conn: Conn, actor: str, intake: Row, *, person_id: int, old_name: str, new_name: str
) -> None:
    """Rerun the conflict check on one intake after a rename, in the
    rename's own transaction. An accepted intake stays accepted; a
    hit on it is what the attention report alerts a supervisor with,
    in the same operation as the edit."""
    hits = _conflict_hits(conn, intake)
    conflict_status, status = _conflict_state(hits)
    if intake["status"] == "accepted":
        status = "accepted"
    note = "; ".join(f"{hit['kind']}: {hit['name']}" for hit in hits)
    history.remember(conn, "intakes", intake)
    helpers.update_fields(
        conn,
        "intakes",
        intake["id"],
        status=status,
        conflict_status=conflict_status,
        conflict_note=note,
    )
    helpers.audit(
        conn,
        actor,
        "intake.conflict_recheck",
        "intakes",
        intake["id"],
        f"conflict={conflict_status} {note} (person {person_id} renamed {old_name} -> {new_name})",
    )


def update_person(
    store: Store,
    actor: str,
    person_id: int,
    *,
    full_name: str = "",
    contact: str | None = None,
    language: str = "",
    household_size: int | None = None,
    monthly_income_cents: int | None = None,
) -> Record:
    """Correct person fields; empty means keep current, never wipe."""
    actor = helpers.require_actor(actor)
    with store.write() as conn:
        row = helpers.get_row(conn, "persons", person_id)
        name = (
            validation.require_text(full_name, "full_name")
            if full_name.strip()
            else row["full_name"]
        )
        new_contact = (
            row["contact"]
            if contact is None or not contact.strip()
            else validation.require_contact(contact, "contact")
        )
        lang = validation.require_language(language) if language.strip() else row["language"]
        size = (
            row["household_size"]
            if household_size is None
            else validation.require_int(household_size, "household_size", minimum=1, maximum=30)
        )
        income = (
            row["monthly_income_cents"]
            if monthly_income_cents is None
            else validation.require_int(
                monthly_income_cents, "monthly_income_cents", 0, 100_000_000
            )
        )
        conn.execute(
            "UPDATE persons SET full_name = ?, normalized_name = ?, contact = ?,"
            " language = ?, household_size = ?, monthly_income_cents = ? WHERE id = ?",
            (name, validation.normalize_name(name), new_contact, lang, size, income, person_id),
        )
        full_name = name
        changes = []
        for field, before, after in (
            ("full_name", row["full_name"], name),
            ("language", row["language"], lang),
            ("household_size", row["household_size"], size),
            ("monthly_income_cents", row["monthly_income_cents"], income),
            ("contact", "***" if row["contact"] else "", "***" if new_contact else ""),
        ):
            if before != after:
                changes.append(f"{field}: {before} -> {after}")
        helpers.audit(
            conn,
            actor,
            "person.update",
            "persons",
            person_id,
            f"{full_name}; " + ("; ".join(changes) or "no change"),
        )
        # Household and income are the eligibility inputs, so editing
        # them invalidates any screening already done: the intake goes
        # back to new and must be screened again. A name correction
        # alone is not an eligibility input: the band recorded at
        # screening was judged under that day's limit and borderline
        # percent, and correcting a spelling must not re-judge it
        # under today's choices (money case 12). The name feeds only
        # the conflict check, which is rechecked in place below.
        if (row["household_size"], row["monthly_income_cents"]) != (size, income):
            stale = conn.execute(
                "SELECT * FROM intakes WHERE person_id = ?"
                " AND status IN ('screening', 'conflict_pending')",
                (person_id,),
            ).fetchall()
            for stale_row in stale:
                history.remember(conn, "intakes", stale_row)
                helpers.update_fields(
                    conn,
                    "intakes",
                    stale_row["id"],
                    status="new",
                    screener_id=None,
                    eligibility="unassessed",
                    eligibility_note="",
                    conflict_status="unchecked",
                    conflict_note="",
                )
                helpers.audit(
                    conn,
                    actor,
                    "intake.screening_invalidated",
                    "intakes",
                    stale_row["id"],
                    "person household/income edited after screening",
                )
        # A rename can create (or clear) a conflict. Recheck both
        # directions in this same operation: the renamed person's own
        # screened intakes and accepted open-matter intakes (they may
        # now be named adverse elsewhere, or match their own
        # opponent), and every other screened or accepted open-matter
        # intake whose opponent matched the old or the new name (their
        # opponent may now be, or may have stopped being, a current
        # client). A hit left on an accepted intake alerts a
        # supervisor through the attention report. Eligibility is not
        # touched: it stands as judged on the screening day.
        if row["full_name"] != name:
            own = conn.execute(
                "SELECT i.* FROM intakes i WHERE i.person_id = ?"
                " AND (i.status IN ('screening', 'conflict_pending')"
                " OR (i.status = 'accepted'"
                " AND EXISTS (SELECT 1 FROM matters m WHERE m.intake_id = i.id"
                " AND m.status IN ('open', 'on_hold')))) ORDER BY i.id",
                (person_id,),
            ).fetchall()
            others = conn.execute(
                "SELECT i.* FROM intakes i WHERE i.person_id != ?"
                " AND (i.status IN ('screening', 'conflict_pending')"
                " OR (i.status = 'accepted'"
                " AND EXISTS (SELECT 1 FROM matters m WHERE m.intake_id = i.id"
                " AND m.status IN ('open', 'on_hold')))) ORDER BY i.id",
                (person_id,),
            ).fetchall()
            for intake in own:
                _recheck_conflict_after_rename(
                    conn,
                    actor,
                    intake,
                    person_id=person_id,
                    old_name=row["full_name"],
                    new_name=name,
                )
            for intake in others:
                opponents = conn.execute(
                    "SELECT full_name FROM adverse_parties WHERE intake_id = ?", (intake["id"],)
                ).fetchall()
                if any(
                    _near_name(opponent["full_name"], row["full_name"])
                    or _near_name(opponent["full_name"], name)
                    for opponent in opponents
                ):
                    _recheck_conflict_after_rename(
                        conn,
                        actor,
                        intake,
                        person_id=person_id,
                        old_name=row["full_name"],
                        new_name=name,
                    )
        return helpers.row_dict(
            conn.execute("SELECT * FROM persons WHERE id = ?", (person_id,)).fetchone()
        )


def list_persons(
    store: Store, *, query: str = "", language: str | None = None, limit: int = 50
) -> list[Record]:
    """Search persons by name substring and/or language, capped.

    Finding one client among duplicates or a 10k import must not dump
    everyone; limit is validated and the cap is named in the result
    size the caller sees.
    """
    limit = validation.require_int(limit, "limit", minimum=1, maximum=500)
    clauses: list[str] = []
    params: list[object] = []
    if query.strip():
        needle = "%" + query.strip().casefold().replace("%", "").replace("_", "") + "%"
        clauses.append("(lower(full_name) LIKE ? OR lower(normalized_name) LIKE ?)")
        params += [needle, needle]
    if language:
        clauses.append("language = ?")
        params.append(validation.require_language(language))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = store.conn.execute(
        f"SELECT * FROM persons{where} ORDER BY full_name, id LIMIT ?", (*params, limit)
    ).fetchall()
    return [helpers.row_dict(row) for row in rows]


def update_staff(
    store: Store,
    actor: str,
    staff_id: int,
    *,
    name: str,
    role: str,
    languages: object,
    capacity: int | None = None,
) -> Record:
    """Correct staff name/role/languages; duplicate guard excludes self."""
    actor, name = helpers.actor_text(actor, name, "name")
    role = validation.require_choice(role, "role", validation.STAFF_ROLES)
    langs = validation.parse_languages(languages)
    with store.write() as conn:
        row = helpers.get_row(conn, "staff", staff_id)
        dup = _duplicate_name_id(conn, "staff", name, role=role, exclude_id=staff_id)
        if dup:
            raise RuleError(f"staff {name} ({role}) already exists as staff {dup}")
        cap = (
            row["capacity"]
            if capacity is None
            else validation.require_int(capacity, "capacity", minimum=1, maximum=500)
        )
        conn.execute(
            "UPDATE staff SET name = ?, role = ?, languages = ?, capacity = ? WHERE id = ?",
            (name, role, ",".join(langs), cap, staff_id),
        )
        return audit_row(conn, actor, "staff.update", "staff", staff_id, f"{name} ({role})")


def update_interpreter(
    store: Store,
    actor: str,
    interpreter_id: int,
    *,
    name: str,
    languages: object,
    modes: object = "",
) -> Record:
    actor, name = helpers.actor_text(actor, name, "name")
    langs = validation.parse_languages(languages)
    with store.write() as conn:
        row = helpers.get_row(conn, "interpreters", interpreter_id)
        dup = _duplicate_name_id(conn, "interpreters", name, exclude_id=interpreter_id)
        if dup:
            raise RuleError(f"interpreter {name} already exists as interpreter {dup}")
        mode_text = row["modes"]
        if isinstance(modes, str) and modes.strip():
            mode_list = [m.strip() for m in modes.split(",") if m.strip()]
            for mode in mode_list:
                validation.require_choice(mode, "mode", validation.APPOINTMENT_MODES)
            mode_text = ",".join(sorted(set(mode_list)))
        conn.execute(
            "UPDATE interpreters SET name = ?, languages = ?, modes = ? WHERE id = ?",
            (name, ",".join(langs), mode_text, interpreter_id),
        )
        return audit_row(conn, actor, "interpreter.update", "interpreters", interpreter_id, name)


def eligibility_band(
    household_size: int, monthly_income_cents: int, choices: UserChoiceSettings
) -> Record:
    limit = choices.eligibility_limit_cents(household_size)
    if monthly_income_cents <= limit:
        band = "within"
    elif monthly_income_cents * 100 <= limit * choices.eligibility_borderline_percent:
        band = "borderline"
    else:
        band = "over"
    return {
        "band": band,
        "limit_cents": limit,
        "household_size": household_size,
        "monthly_income_cents": monthly_income_cents,
    }


def get_intake(store: Store, intake_id: int) -> Record:
    return intake_detail(store.conn, intake_id)


INTAKE_STATUSES = ("new", "screening", "conflict_pending", "accepted", "declined")


def intake_detail(conn: Conn, intake_id: int) -> Record:
    intake = helpers.row_dict(helpers.get_row(conn, "intakes", intake_id))
    intake["adverse_parties"] = [
        r["full_name"]
        for r in conn.execute(
            "SELECT full_name FROM adverse_parties WHERE intake_id = ? ORDER BY id", (intake_id,)
        ).fetchall()
    ]
    person = helpers.get_row(conn, "persons", intake["person_id"])
    intake["person_name"] = person["full_name"]
    intake["person_language"] = person["language"]
    return intake


# Intakes by status; a bogus status is refused by name.
list_intakes = listing.detail_lister(
    "intakes|received_on, id|status:str?", intake_detail, ("choice:status", INTAKE_STATUSES)
)
