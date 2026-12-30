"""CSV schemas and per-row importers (split from csv_import)."""

from collections.abc import Sequence

from . import funding, governance, helpers, intakes, outreach, partners, validation, volunteers
from .declared import schema_map
from .entries import Record, StrList
from .errors import ValidationError
from .money import currency_exponent, format_entry_money, parse_money_minor
from .store import Store

# entity -> (required columns, optional columns)
# adverse_parties is required for intakes: an old file without the
# column would enter every intake with its opponents silently lost,
# breaking the conflict check. A present column with an empty cell
# is the user stating there is no opponent, and imports as before.
CSV_SCHEMAS = schema_map(
    """
persons: full_name language household_size monthly_income_cents | contact
staff: name role languages capacity | active
intakes: person_id issue_area summary received_on adverse_parties | urgency status
  person_name person_contact
partners: organisation response_target_days | contact issue_areas active
volunteers: full_name applied_on | contact languages skills source supervisor_id hours_per_week
  status
programmes: name | issue_area description active
locations: name | kind address area contact_name contact capacity step_free hearing_loop
  partner_id note active
board_members: full_name appointed_on | role term_ends_on contact note active
    """
)


def _parse_int_cell(value: str, field: str) -> int:
    text = value.strip()
    if not text:
        raise ValidationError(f"cell '{field}': is empty; write a value in this cell")
    if "_" in text:
        raise ValidationError(
            f"cell '{field}': write a whole number without underscores, not {value!r}"
        )
    try:
        return int(text)
    except ValueError:
        raise ValidationError(f"cell '{field}': write a whole number, not {value!r}") from None


def _present_cell(row: dict[str, str], field: str, write: str) -> str | None:
    """Optional column value, or None when the column is absent.

    Absent means a hand-written file and keeps the documented
    default. Present but blank is a mistake in that row: an empty
    cell is never program-filled, it fails naming the cell.
    """
    if field not in row:
        return None
    text = row[field].strip()
    if not text:
        raise ValidationError(f"cell '{field}': is empty; write {write} in this cell")
    return text


def _bounded_income(value: str, currency: str = "", *, export_shaped: bool = False) -> int:
    """Same 0..100000000 ceiling as edit-person; a huge imported
    income is a named line error, never a raw OverflowError.

    An export-shaped file (it carries the export's ``id`` column)
    with a bare-number income does not state its unit: an old export
    wrote minor units (210000 for 2100.00), a current one writes
    whole units with a decimal point (2100.00), and a spreadsheet
    re-save can strip that point. Guessing either way silently
    moves the money by the minor-unit factor, so the row is refused
    until the unit is written explicitly. A hand-written file has
    no ``id`` column and its plain number stays whole units.
    """
    if not value.strip():
        raise ValidationError("cell 'monthly_income_cents': is empty; write a value in this cell")
    if export_shaped and currency_exponent(currency) > 0 and value.strip().lstrip("-").isdigit():
        raise ValidationError(
            "cell 'monthly_income_cents': this file has the export 'id' column but a"
            f" bare number {value.strip()!r}, so its unit is not stated; an old export"
            " wrote cents (210000 = 2100.00) and a current one writes whole units"
            " (2100.00) — write the income in whole units with a decimal point,"
            " e.g. 2100.00, so it is never multiplied or divided in silence"
        )
    try:
        amount = parse_money_minor(value, field="monthly_income_cents", currency=currency)
    except ValueError as exc:
        raise ValidationError(f"cell 'monthly_income_cents': {exc}") from None
    if not 0 <= amount <= 100_000_000:
        limit = format_entry_money(100_000_000, currency)
        raise ValidationError(
            f"cell 'monthly_income_cents': write a number from 0 to {limit}, not {value!r}"
        )
    return amount


def _resolve_intake_person_id(conn: helpers.Conn, row: dict[str, str]) -> int:
    """Whose intake this row is, in this clinic's own person ids.

    A person_id is only a number inside the clinic that wrote the
    file: person 1 there may be a different person here, so an
    export carries person_name (and person_contact) and the row is
    remapped to the matching person in this clinic. No match, or a
    name shared by several people here, refuses the row instead of
    attaching it to whoever holds that id here. An old export with
    no name at all is refused for the same reason; a hand-written
    file with neither name nor export id column states this
    clinic's own person_id, and imports as before.
    """
    if "person_name" not in row and "person_contact" not in row:
        if "id" in row:
            raise ValidationError(
                "cell 'person_name': this file is an export, and its person_id is"
                " the exporting clinic's number, which may be a different person"
                " here; re-export so the file carries person_name, or add"
                " person_name (and person_contact) columns naming each person"
            )
        return _parse_int_cell(row["person_id"], "person_id")
    name = row.get("person_name", "").strip()
    contact = row.get("person_contact", "").strip()
    if name == "***" or contact == "***":
        raise ValidationError(
            "cell 'person_name': '***' is a masked export, so the person's name"
            " is hidden; import the unmasked export, or write the person's"
            " name in this cell"
        )
    if not name:
        raise ValidationError(
            "cell 'person_name': is empty; write the person's name in this cell"
            " so the intake is matched by name, not by person_id alone"
        )
    _parse_int_cell(row["person_id"], "person_id")  # the cell must still be a number
    normalized = validation.normalize_name(name)
    candidates = [
        person_id
        for person_id, stored_full, stored_normalized, stored_contact in conn.execute(
            "SELECT id, full_name, normalized_name, contact FROM persons"
            " WHERE normalized_name = ? OR full_name = ?",
            (normalized, name),
        ).fetchall()
        # As in the duplicate check: a non-empty normalised match
        # counts, otherwise (Arabic names normalise to "") the
        # actual names must match.
        if (
            (normalized and normalized == stored_normalized)
            or name.casefold() == stored_full.strip().casefold()
        )
        and (not contact or (stored_contact or "").strip().casefold() == contact.casefold())
    ]
    if len(candidates) == 1:
        return int(candidates[0])
    if not candidates:
        raise ValidationError(
            f"cell 'person_name': no person named {name!r}"
            + (f" with contact {contact!r}" if contact else "")
            + " in this clinic; import the persons file first, or fix the name"
            " -- the intake was not attached to the file's person_id"
        )
    raise ValidationError(
        f"cell 'person_contact': {len(candidates)} people here are named {name!r}"
        + (" with that contact" if contact else "")
        + "; write person_contact to tell them apart, so the intake is not"
        " attached to the wrong one"
    )


def _duplicate_reason(
    conn: helpers.Conn, entity: str, row: dict[str, str], currency: str = ""
) -> str | None:
    """Why this row duplicates a record already stored, or None.

    A spreadsheet pasted twice, or the same file imported again after
    fixing one bad row, must not silently create a second person,
    staff member, or intake: the duplicate is reported by line and
    skipped, exactly like any other bad row. Matching is narrow on
    purpose — a person matches on normalised name plus the same
    non-empty contact, or on every imported field exactly (so a
    contactless row re-imported after fixing another row is still
    caught), staff on name plus role, an intake on person, issue,
    summary, and received date — so two different people who merely
    share a name still import.
    """
    if entity == "persons":
        contact = row.get("contact", "").strip()
        full_name = row["full_name"].strip()
        normalized = validation.normalize_name(full_name)

        def same_name(stored_full: str, stored_normalized: str) -> bool:
            # normalize_name folds Latin accents but drops Arabic
            # letters entirely, so two different Arabic names both
            # normalise to "". A non-empty normalised match counts;
            # otherwise the actual names must match.
            # Re-fold the stored name too: a row stored before the
            # folding rule changed carries the old normalized form.
            if normalized and normalized in (
                stored_normalized,
                validation.normalize_name(stored_full),
            ):
                return True
            return full_name.casefold() == stored_full.strip().casefold()

        if contact:
            candidates = conn.execute(
                "SELECT id, full_name, normalized_name, contact FROM persons"
                " WHERE contact = ? COLLATE NOCASE OR normalized_name = ? OR full_name = ?",
                (contact, normalized, full_name),
            ).fetchall()
            for person_id, stored_full, stored_normalized, stored_contact in candidates:
                if same_name(stored_full, stored_normalized) and (
                    (stored_contact or "").strip().casefold() == contact.casefold()
                ):
                    return f"duplicate of person {person_id} (same name and contact), skipped"
        try:
            household_size = int(row["household_size"].strip())
            monthly_income_cents = _bounded_income(
                row["monthly_income_cents"], currency, export_shaped="id" in row
            )
        except ValueError:
            return None  # the row importer reports the bad cell itself
        candidates = conn.execute(
            "SELECT id, full_name, normalized_name FROM persons"
            " WHERE language = ? AND household_size = ? AND monthly_income_cents = ?"
            " AND COALESCE(contact, '') = ? COLLATE NOCASE"
            " AND (normalized_name = ? OR full_name = ?)",
            (
                row["language"].strip().lower(),
                household_size,
                monthly_income_cents,
                contact,
                normalized,
                full_name,
            ),
        ).fetchall()
        for person_id, stored_full, stored_normalized in candidates:
            if same_name(stored_full, stored_normalized):
                return f"duplicate of person {person_id} (identical record), skipped"
    elif entity == "staff":
        found = conn.execute(
            "SELECT id FROM staff WHERE name = ? AND role = ? AND active = 1",
            (row["name"].strip(), row["role"].strip()),
        ).fetchone()
        if found is not None:
            return f"duplicate of staff {found[0]} (same name and role), skipped"
    elif entity == "intakes":
        try:
            person_id = _resolve_intake_person_id(conn, row)
        except ValidationError:
            return None  # the row importer reports the bad reference itself
        found = conn.execute(
            "SELECT id FROM intakes WHERE person_id = ? AND issue_area = ?"
            " AND summary = ? AND received_on = ?",
            (
                person_id,
                row["issue_area"].strip(),
                row["summary"].strip(),
                row["received_on"].strip(),
            ),
        ).fetchone()
        if found is not None:
            return f"duplicate of intake {found[0]} (same person, issue, summary, date), skipped"
    return None


def _import_person_row(store: Store, actor: str, row: dict[str, str], currency: str = "") -> Record:
    return intakes.add_person(
        store,
        actor,
        full_name=row["full_name"],
        language=row["language"],
        household_size=_parse_int_cell(row["household_size"], "household_size"),
        monthly_income_cents=_bounded_income(
            row["monthly_income_cents"], currency, export_shaped="id" in row
        ),
        contact=row.get("contact", ""),
    )


def _import_staff_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    # Capacity is the clinic's choice per staff member; a blank cell
    # is reported by name instead of inventing a default.
    capacity = _parse_int_cell(row["capacity"], "capacity")
    # "active" is the staff export's own last column; re-importing an
    # export into a fresh clinic must keep an inactive member inactive,
    # never reject the file or silently resurrect them. A present but
    # blank cell is an error naming the cell, never a guessed flag.
    active_text = row.get("active", "").strip()
    if "active" in row and not active_text:
        raise ValidationError("cell 'active': is empty; write 1 or 0 in this cell")
    record = intakes.add_staff(
        store,
        actor,
        name=row["name"],
        role=row["role"],
        languages=row["languages"].replace(";", ","),
        capacity=capacity,
    )
    if active_text and not _parse_bool_cell(active_text, "active"):
        record = intakes.deactivate_staff(store, actor, int(record["id"]))
    return record


def _split_adverse_parties(cell: str) -> list[str]:
    """Split the '; '-separated opponents cell, honouring escapes.

    The export writes a ';' inside one opponent's name as '\\;' and
    a backslash as '\\\\', so that opponent stays one party on
    re-import. A backslash before anything else is kept as written,
    so hand-written names are never rewritten.
    """
    parties: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(cell):
        char = cell[index]
        if char == "\\" and index + 1 < len(cell) and cell[index + 1] in ";\\":
            current.append(cell[index + 1])
            index += 2
        elif char == ";":
            parties.append("".join(current).strip())
            current = []
            index += 1
        else:
            current.append(char)
            index += 1
    parties.append("".join(current).strip())
    return [party for party in parties if party]


def _import_intake_row(
    store: Store, actor: str, row: dict[str, str], clinic_timezone: str = ""
) -> Record:
    # "status" is the intake export's own column. Only a new intake
    # may enter by CSV: a screened or decided one carries screening,
    # conflict, and decision records this file does not hold, so
    # importing it as new would silently undo that work. It fails by
    # row, naming status, while new rows in the same file import.
    status = row.get("status", "").strip()
    if "status" in row and not status:
        raise ValidationError("cell 'status': is empty; write the intake status in this cell")
    if status and status not in intakes.INTAKE_STATUSES:
        raise ValidationError(
            f"cell 'status': write one of {', '.join(intakes.INTAKE_STATUSES)}, not {status!r}"
        )
    if status and status != "new":
        raise ValidationError(
            f"cell 'status': this intake is already {status}; CSV import only"
            " creates new intakes, so move a screened or decided intake with"
            " a backup restore, not this file"
        )
    adverse = _split_adverse_parties(row.get("adverse_parties", ""))
    if "***" in adverse:
        # A masked export hides the opponent behind ***; importing
        # it would record a party literally named *** and lose the
        # real name the conflict check needs.
        raise ValidationError(
            "cell 'adverse_parties': '***' is a masked export, so the opponent"
            " name is hidden; import the unmasked export, or write the"
            " opponent names in this cell"
        )
    return intakes.add_intake(
        store,
        actor,
        person_id=_resolve_intake_person_id(store.conn, row),
        issue_area=row["issue_area"],
        summary=row["summary"],
        urgency=_present_cell(row, "urgency", "the urgency") or "normal",
        received_on=row["received_on"],
        adverse_parties=adverse,
        clinic_timezone=clinic_timezone,
    )


def _import_partner_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    # The response target is the clinic's own choice; an empty cell is
    # reported by name instead of inventing a default.
    target = _parse_int_cell(row["response_target_days"], "response_target_days")
    # "active" is the partner export's own last column; re-importing
    # an export into a fresh clinic must keep a retired partner
    # retired, never reject the file or silently resurrect them.
    active_text = row.get("active", "").strip()
    if "active" in row and not active_text:
        raise ValidationError("cell 'active': is empty; write 1 or 0 in this cell")
    record = partners.add_partner(
        store,
        actor,
        organisation=row["organisation"],
        contact=row.get("contact", ""),
        issue_areas=row.get("issue_areas", "").replace(";", ","),
        response_target_days=target,
    )
    if active_text and not _parse_bool_cell(active_text, "active"):
        record = partners.deactivate_partner(store, actor, int(record["id"]))
    return record


def _import_volunteer_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    supervisor = (
        _parse_int_cell(row["supervisor_id"], "supervisor_id")
        if row.get("supervisor_id", "").strip()
        else None
    )
    hours_text = _present_cell(row, "hours_per_week", "the hours per week")
    hours = _parse_int_cell(hours_text, "hours_per_week") if hours_text is not None else 0
    # "status" is the volunteer export's own column; re-importing an
    # export into a fresh clinic must keep the pipeline stage the
    # source clinic recorded, never reject the file or reset it to
    # applicant. A present but blank cell is an error naming it.
    status = row.get("status", "").strip()
    if "status" in row and not status:
        raise ValidationError("cell 'status': is empty; write the volunteer status in this cell")
    if status and status not in validation.VOLUNTEER_STATUSES:
        raise ValidationError(
            f"cell 'status': write one of {', '.join(validation.VOLUNTEER_STATUSES)},"
            f" not {status!r}"
        )
    return volunteers.add_volunteer(
        store,
        actor,
        full_name=row["full_name"],
        status=status or "applicant",
        applied_on=row["applied_on"],
        contact=row.get("contact", ""),
        languages=row.get("languages", "").replace(";", ","),
        skills=row.get("skills", "").replace(";", ","),
        source=row.get("source", ""),
        supervisor_id=supervisor,
        hours_per_week=hours,
    )


def _import_programme_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    active = _export_active_flag(row)
    record = funding.add_programme(
        store,
        actor,
        name=row["name"],
        issue_area=row.get("issue_area", "").strip() or None,
        description=row.get("description", ""),
    )
    if not active:
        record = funding.deactivate_programme(store, actor, int(record["id"]))
    return record


def _parse_bool_cell(value: str, field: str) -> bool:
    text = value.strip().lower()
    if text in ("", "0", "no", "false"):
        return False
    if text in ("1", "yes", "true"):
        return True
    raise ValidationError(f"cell '{field}': write yes or no, not {value!r}")


def _export_active_flag(row: dict[str, str]) -> bool:
    """The export's own ``active`` column, honoured on re-import.

    Absent column means a hand-written file: the record imports
    active, as before. A present but blank cell is an error naming
    the cell, never a guessed flag.
    """
    if "active" not in row:
        return True
    text = row["active"].strip()
    if not text:
        raise ValidationError("cell 'active': is empty; write 1 or 0 in this cell")
    return _parse_bool_cell(text, "active")


def _import_location_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    active = _export_active_flag(row)
    kind_text = _present_cell(row, "kind", "the location kind")
    capacity_text = _present_cell(row, "capacity", "the capacity")
    step_free_text = _present_cell(row, "step_free", "yes or no")
    hearing_loop_text = _present_cell(row, "hearing_loop", "yes or no")
    record = outreach.add_location(
        store,
        actor,
        name=row["name"],
        kind=kind_text or "community_venue",
        address=row.get("address", ""),
        area=row.get("area", ""),
        contact_name=row.get("contact_name", ""),
        contact=row.get("contact", ""),
        capacity=_parse_int_cell(capacity_text, "capacity") if capacity_text is not None else 0,
        step_free=_parse_bool_cell(step_free_text, "step_free")
        if step_free_text is not None
        else False,
        hearing_loop=_parse_bool_cell(hearing_loop_text, "hearing_loop")
        if hearing_loop_text is not None
        else False,
        partner_id=_parse_int_cell(row["partner_id"], "partner_id")
        if row.get("partner_id", "").strip()
        else None,
        note=row.get("note", ""),
    )
    if not active:
        record = outreach.deactivate_location(store, actor, int(record["id"]))
    return record


def _import_board_member_row(store: Store, actor: str, row: dict[str, str]) -> Record:
    active = _export_active_flag(row)
    record = governance.add_board_member(
        store,
        actor,
        full_name=row["full_name"],
        appointed_on=row["appointed_on"],
        role=_present_cell(row, "role", "the board role") or "trustee",
        term_ends_on=row.get("term_ends_on", "").strip() or None,
        contact=row.get("contact", ""),
        note=row.get("note", ""),
    )
    if not active:
        record = governance.retire_board_member(store, actor, int(record["id"]))
    return record


_ROW_IMPORTERS = {
    "persons": _import_person_row,
    "staff": _import_staff_row,
    "intakes": _import_intake_row,
    "partners": _import_partner_row,
    "volunteers": _import_volunteer_row,
    "programmes": _import_programme_row,
    "locations": _import_location_row,
    "board_members": _import_board_member_row,
}


def _validate_header(entity: str, fieldnames: Sequence[str] | None) -> StrList:
    if entity not in CSV_SCHEMAS:
        raise ValidationError(f"csv entity must be one of: {', '.join(sorted(CSV_SCHEMAS))}")
    if not fieldnames:
        raise ValidationError("line 1: the file has no header row; add the column names first")
    required, optional = CSV_SCHEMAS[entity]
    header = [name.strip() for name in fieldnames]
    # "id" is the export's own first column; re-importing an export
    # must not fail on it. It is ignored, never trusted as identity.
    unknown = sorted(set(header) - set(required) - set(optional) - {"id"})
    if unknown:
        # A damaged header may carry invisible characters (a NUL from
        # a binary copy saved as CSV); name them by code point, never
        # echo the raw character into the message or the terminal.
        shown = [
            "".join(char if char.isprintable() else f"(U+{ord(char):04X})" for char in name)
            for name in unknown
        ]
        raise ValidationError(
            f"line 1 (header): unknown column(s) {', '.join(shown)}; "
            "remove or rename them to match the documented columns"
        )
    missing = [name for name in required if name not in header]
    if missing:
        hint = (
            "; write each intake's opponents in adverse_parties (empty cell"
            " when there is none) so no opponent is silently lost"
            if "adverse_parties" in missing
            else ""
        )
        raise ValidationError(
            f"line 1 (header): missing column(s) {', '.join(missing)}; add them to the header{hint}"
        )
    if len(header) != len(set(header)):
        raise ValidationError("line 1 (header): a column name appears twice; keep each name once")
    return header
