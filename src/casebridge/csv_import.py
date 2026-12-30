"""CSV import with per-row savepoints, plus CSV export.

Bulk onboarding (a spreadsheet of persons from a partner clinic, a
staff roster) must not fail wholesale because one row is malformed,
and must not silently drop the bad row either. Each row runs inside
its own SAVEPOINT within one outer transaction: good rows commit,
bad rows roll back alone and are reported with their line number and
the exact validation error. Unknown or missing columns reject the
whole file before any row is touched, because a shifted column would
corrupt every row after it.

List-valued cells (languages, adverse parties) use ``;`` as the
separator so ordinary CSV quoting stays simple.
"""

import csv
import hashlib
import io
import os
from pathlib import Path

from . import helpers
from .csv_exports import EXPORT_QUERIES as _EXPORT_QUERIES
from .csv_import_rows import (
    _ROW_IMPORTERS,
    CSV_SCHEMAS,
    _bounded_income,
    _duplicate_reason,
    _import_board_member_row,
    _import_intake_row,
    _import_location_row,
    _import_partner_row,
    _import_person_row,
    _import_programme_row,
    _import_staff_row,
    _import_volunteer_row,
    _parse_bool_cell,
    _parse_int_cell,
    _validate_header,
)
from .entries import Record
from .errors import CasebridgeError, ValidationError
from .import_files import decode_csv_bytes
from .settings import currency_exponent
from .store import Store

__all__ = [
    "CSV_SCHEMAS",
    "_ROW_IMPORTERS",
    "_bounded_income",
    "_duplicate_reason",
    "_import_board_member_row",
    "_import_intake_row",
    "_import_location_row",
    "_import_partner_row",
    "_import_person_row",
    "_import_programme_row",
    "_import_staff_row",
    "_import_volunteer_row",
    "_parse_bool_cell",
    "_parse_int_cell",
    "_validate_header",
    "export_csv_text",
    "import_csv_file",
    "import_csv_text",
    "preview_csv_text",
    "write_csv_export",
]


class _PreviewRollback(Exception):
    """Internal: unwind the preview transaction, keep the result."""

    def __init__(self, result: Record) -> None:
        self.result = result


def _plain_row_message(line_number: int, header: list[str], message: str) -> str:
    """One plain failure naming the file line and the cell to fix."""
    if message.startswith("cell '"):
        return f"line {line_number}, {message}"
    first, _, rest = message.partition(" ")
    if first in header and rest:
        plain = rest.replace(
            "must be a non-blank string", "is empty; write a value in this cell"
        ).replace("is required but the cell is empty", "is empty; write a value in this cell")
        return f"line {line_number}, cell '{first}': {plain}"
    return f"line {line_number}: {message}"


def _unclosed_quote_error(error: csv.Error, line_number: int = 0) -> ValidationError:
    """Whole-file refusal for malformed quoting.

    An unclosed quote swallows every following row into one cell, so
    no row after it can be trusted; the file is refused whole and
    nothing from it is imported.
    """
    where = f"line {line_number}: " if line_number else ""
    return ValidationError(
        f"{where}unclosed quote or malformed CSV ({error}); "
        "fix the quoting and import again, nothing was imported from this file"
    )


def preview_csv_text(
    store: Store, actor: str, entity: str, text: str, currency: str = "", clinic_timezone: str = ""
) -> Record:
    """Same validation as apply, nothing kept.

    Runs the real import inside one transaction and rolls it all
    back -- rows, audit, file_id -- so preview errors are exactly
    the errors apply would report (case/whitespace duplicates,
    non-numeric cells, header order), never a lighter guess.
    """
    try:
        return _import_csv_text(
            store,
            actor,
            entity,
            text,
            dry_run=True,
            currency=currency,
            clinic_timezone=clinic_timezone,
        )
    except _PreviewRollback as rollback:
        return rollback.result


def import_csv_text(
    store: Store, actor: str, entity: str, text: str, currency: str = "", clinic_timezone: str = ""
) -> Record:
    """Import CSV text; returns imported ids and per-row failures.

    ``partial`` is True when some rows failed; the CLI maps that to
    exit code 1 so scripts notice without losing the good rows.
    """
    return _import_csv_text(
        store,
        actor,
        entity,
        text,
        dry_run=False,
        currency=currency,
        clinic_timezone=clinic_timezone,
    )


def _applied_marker_ids(text: str, canonical: str) -> tuple[str, ...]:
    """Every marker this file may already be stored under.

    The current marker hashes the canonical text. Before line endings
    were normalised the marker hashed the exact text, so a Windows
    file applied then sits in applied_import_files under its old
    BOM/CRLF marker, which the canonical marker never equals. Check
    the old and new markers together: the exact text as presented,
    plus the same rows in the other ordinary spellings (BOM or not,
    LF/CRLF/CR, no final newline or one final blank line), so the
    file is refused however it was saved before or after the update.
    """
    core = canonical.rstrip("\n")
    spellings = {text, canonical}
    for bom in ("", "\ufeff"):
        for ending in ("\n", "\r\n", "\r"):
            body = core.replace("\n", ending)
            spellings.update(bom + body + ending * count for count in (0, 1, 2))
    return tuple(
        sorted(
            {hashlib.sha256(spelling.encode("utf-8")).hexdigest()[:16] for spelling in spellings}
        )
    )


def _import_csv_text(
    store: Store,
    actor: str,
    entity: str,
    text: str,
    *,
    dry_run: bool,
    currency: str = "",
    clinic_timezone: str = "",
) -> Record:
    actor = helpers.require_actor(actor)
    # File identity is the rows, not the saving program's bytes: the
    # same file re-saved by Windows Excel gains a BOM and CRLF line
    # endings (and maybe a final blank line) without one row changing,
    # so normalise those away or the file would apply twice.
    canonical = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    canonical = canonical.rstrip("\n") + "\n"
    file_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    # The applied marker is data (applied_import_files), not audit
    # history: restoring a backup rolls it back with the rows, so
    # a file imported after the backup can be imported again. A file
    # applied before the canonical marker existed is stored under its
    # old exact-text marker, so both markers are checked together or
    # that file would apply a second time after the update.
    marker_ids = _applied_marker_ids(text, canonical)
    placeholders = ", ".join("?" * len(marker_ids))
    previous = store.conn.execute(
        "SELECT imported FROM applied_import_files "
        f"WHERE entity = ? AND file_id IN ({placeholders})",
        (entity, *marker_ids),
    ).fetchone()
    if previous is not None and previous["imported"]:
        message = (
            f"this exact file was already applied (file_id={file_id}); "
            "refusing to apply it twice — edit the file or import only new rows"
        )
        if dry_run:
            # Count the file's data rows so preview numbers add up with
            # the rows listed; a duplicate file fails every row, not one.
            dup_header = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
            dup_delim = (
                "\t"
                if "\t" in dup_header
                else ";"
                if ";" in dup_header and "," not in dup_header
                else ","
            )
            try:
                dup_rows = list(
                    csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=dup_delim, strict=True)
                )[1:]
            except csv.Error as error:
                raise _unclosed_quote_error(error) from None
            data_rows = sum(1 for row in dup_rows if len(row) > 1 or (row and row[0].strip()))
            return {
                "entity": entity,
                "imported_ids": [],
                "imported": 0,
                "failed": max(data_rows, 1),
                "failures": [{"line": 1, "error_code": "validation", "message": message}],
                "partial": True,
                "applied": False,
                "file_id": file_id,
                "message": "preview only; nothing applied yet",
            }
        raise ValidationError(message)
    header_line = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
    delimiter = (
        "\t"
        if "\t" in header_line
        else ";"
        if ";" in header_line and "," not in header_line
        else ","
    )
    # strict=True: an unclosed quote must refuse the file plainly,
    # not swallow the opponent cell and every following row into one
    # cell in silence. Rows are read whole before any is applied, so
    # a malformed quote imports nothing, not even the good rows
    # before it.
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter, strict=True)
    try:
        header = _validate_header(entity, reader.fieldnames)
        # Header validation strips spaces around column names (a sheet
        # written "full_name, language, ..." is ordinary), so the row
        # reader must use those same stripped names; otherwise every
        # cell under a spaced name reads as empty.
        reader.fieldnames = header
        raw_rows = [(reader.line_num, raw_row) for raw_row in reader]
    except csv.Error as error:
        raise _unclosed_quote_error(error, reader.line_num or 1) from None
    importer = _ROW_IMPORTERS[entity]
    imported: list[int] = []
    failures: list[Record] = []
    seen_rows: dict[tuple[str, ...], int] = {}
    with store.write() as conn:
        for line_number, raw_row in raw_rows:  # true file line, blank lines included
            values = list(raw_row.values()) if raw_row else []
            if (
                raw_row is None
                or all(value is None for value in values)
                or (len(values) == 1 and not str(values[0] or "").strip())
            ):
                continue  # truly blank line ignored; a ,, row is a counted failure
            row = {name: _unescape_formula_cell(raw_row.get(name) or "") for name in header}
            extra = raw_row.get(None)
            savepoint = f"csv_row_{line_number}"
            conn.execute(f"SAVEPOINT {savepoint}")
            try:
                if extra:
                    raise ValidationError(f"row has {len(extra)} extra field(s) beyond the header")
                fingerprint = tuple(row[name].strip() for name in header)
                if fingerprint in seen_rows:
                    raise ValidationError(
                        f"duplicate row: identical to line {seen_rows[fingerprint]}, skipped"
                    )
                seen_rows[fingerprint] = line_number
                duplicate = _duplicate_reason(conn, entity, row, currency)
                if duplicate is not None:
                    raise ValidationError(duplicate)
                record = (
                    importer(store, actor, row, currency)  # type: ignore[call-arg]
                    if entity == "persons"
                    else importer(store, actor, row, clinic_timezone)  # type: ignore[call-arg]
                    if entity == "intakes"
                    else importer(store, actor, row)
                )
            except CasebridgeError as exc:
                conn.execute(f"ROLLBACK TO {savepoint}")
                conn.execute(f"RELEASE {savepoint}")
                failures.append(
                    {
                        "line": line_number,
                        "error_code": exc.code,
                        "message": _plain_row_message(line_number, header, exc.message),
                    }
                )
            else:
                conn.execute(f"RELEASE {savepoint}")
                imported.append(int(record["id"]))
        if imported:
            conn.execute(
                "INSERT OR REPLACE INTO applied_import_files "
                "(entity, file_id, imported, created_at) VALUES (?, ?, ?, ?)",
                (entity, file_id, len(imported), helpers.now_iso()),
            )
        helpers.audit(
            conn,
            actor,
            "csv.import",
            entity,
            0,
            f"imported={len(imported)} failed={len(failures)} file_id={file_id}",
        )
        result: Record = {
            "entity": entity,
            "imported_ids": imported,
            "imported": len(imported),
            "failed": len(failures),
            "failures": failures,
            "partial": bool(failures),
            "applied": bool(imported) and not dry_run,
            "file_id": file_id,
            "message": (
                "preview only; nothing applied yet"
                if dry_run
                else "applied"
                if imported
                else "nothing was imported; the file was not applied"
            ),
        }
        if dry_run:
            raise _PreviewRollback(result)
    return result


def import_csv_file(
    store: Store,
    actor: str,
    entity: str,
    path: str | Path,
    encoding: str | None = None,
    currency: str = "",
    clinic_timezone: str = "",
) -> Record:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise ValidationError(f"cannot read csv file {path}: {exc}") from None
    return import_csv_text(
        store,
        actor,
        entity,
        decode_csv_bytes(data, encoding),
        currency,
        clinic_timezone=clinic_timezone,
    )


_MASKED_COLUMNS = frozenset(
    {
        "full_name",
        "person_name",
        "person_contact",
        "name",
        "display_name",
        "organisation",
        "title",
        "description",
        "reference",
        "badge_code",
        "reason",
        "contact",
        "contact_name",
        "address",
        "monthly_income_cents",
        "summary",
        "adverse_parties",
        "source",
        "note",
        "decision_reason",
        "eligibility_note",
        "conflict_note",
        "normalized_name",
        "certificate_ref",
        "question",
        "persona",
        "firm",
        "label",
        "invoice_ref",
        "tag",
        "location",
        "insurer",
        "policy_ref",
        "claim_ref",
        "vendor",
        "provider",
        "skills",
        "area",
        "role_title",
        "team",
        "code",
    }
)


def export_csv_text(store: Store, entity: str, *, masked: bool = False, currency: str = "") -> str:
    """Register CSV; masked replaces identifying columns with *** so
    the file can be shared with a partner/funder without client data."""
    if entity not in _EXPORT_QUERIES:
        raise ValidationError(f"csv entity must be one of: {', '.join(sorted(_EXPORT_QUERIES))}")
    columns, sql = _EXPORT_QUERIES[entity]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in store.conn.execute(sql).fetchall():
        writer.writerow(
            [
                "***"
                if masked and column in _MASKED_COLUMNS and row[column] not in (None, "")
                else _export_cell(column, row[column], currency)
                for column in columns
            ]
        )
    return buffer.getvalue()


def _export_cell(column: str, value: object, currency: str = "") -> object:
    """Money leaves in whole units, the way entry reads it back.

    Income is stored in the chosen currency's minor units, while
    entry and import read a plain number as whole units. Export the
    major-unit amount at that currency's exponent so re-import in
    the same currency reads back exactly the stored minor units.
    """
    if column == "monthly_income_cents" and isinstance(value, int):
        exponent = currency_exponent(currency)
        sign = "-" if value < 0 else ""
        whole, frac = divmod(abs(value), 10**exponent)
        if exponent == 0:
            return f"{sign}{whole}"
        return f"{sign}{whole}.{frac:0{exponent}d}"
    return _formula_safe(value)


def _formula_leading(value: str) -> bool:
    """True when a spreadsheet could read the cell as a formula."""
    return value.lstrip(" \t\r")[:1] in ("=", "+", "-", "@")


def _formula_safe(value: object) -> object:
    """Spreadsheet formula injection: a cell starting = + - @ (or blank
    space then one of those) executes on open; prefix an apostrophe.

    A stored value that already starts with an apostrophe before a
    formula character (or another apostrophe) gets one more, so the
    import side can tell the escape apart from the stored text and
    the roundtrip returns the value byte-for-byte.
    """
    if isinstance(value, str) and (
        _formula_leading(value)
        or (value[:1] == "'" and (_formula_leading(value[1:]) or value[1:2] == "'"))
    ):
        return "'" + value
    return value


def _unescape_formula_cell(value: str) -> str:
    """Undo the export apostrophe escape, and only that escape.

    ``'+442071234567`` in an export is the stored phone number
    ``+442071234567``; ``''=Odd`` is the stored name ``'=Odd``.
    An apostrophe before ordinary text is the user's own and stays.
    """
    if value[:1] == "'" and (_formula_leading(value[1:]) or value[1:2] == "'"):
        return value[1:]
    return value


def write_csv_export(
    store: Store, entity: str, path: str | Path, *, masked: bool = False, currency: str = ""
) -> Record:
    """Write a CSV export owner-only; exports identify clients."""
    text = export_csv_text(store, entity, masked=masked, currency=currency)
    target = Path(path)
    if target.is_symlink():
        raise ValidationError(f"refusing to write export through symlink {target}")
    fd = helpers.open_private_file(target)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    # Count CSV records, not physical lines: a quoted free-text cell
    # may contain newlines and is still one exported record.
    rows = max(0, sum(1 for _ in csv.reader(io.StringIO(text))) - 1)
    return {"path": str(target), "entity": entity, "rows": rows, "masked": masked}
