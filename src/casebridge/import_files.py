"""Ordinary erroneous files: report each mistake, keep good rows.

A spreadsheet from a partner clinic carries ordinary mistakes: a
missing line or cell, a date written another way, the same row
twice. These helpers read such a file without guessing: every bad
row becomes a problem naming its line (and cell, when known) in
plain English, good rows come back once with their line
numbers, and a header that does not match stops the whole file
before any row is touched, because a shifted column would corrupt
every row after it. CSV shape follows RFC 4180 (header row, comma
fields, quoted fields may contain commas); dates are ISO 8601
YYYY-MM-DD, never a guessed day/month order. See
docs/sources-and-settings.md for the sources.
"""

import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date

from .errors import ValidationError
from .validation import parse_date


@dataclass(frozen=True)
class RowProblem:
    """One bad row: its line in the file and what to fix."""

    line: int
    message: str


@dataclass(frozen=True)
class ImportRow:
    line: int
    cells: dict[str, str]


def _decode_utf16(data: bytes, encoding: str) -> str:
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        raise ValidationError(
            "this file looks like UTF-16 (Excel Unicode Text) but is damaged "
            "or truncated; export it again from Excel and import the new "
            "copy; nothing was imported and no character was guessed"
        ) from None


def decode_csv_bytes(data: bytes, encoding: str | None = None) -> str:
    """Decode a CSV file's bytes without ever losing a character.

    UTF-8 (with or without BOM) is read directly. Anything else —
    the ordinary case is an Arabic Windows Excel export in
    Windows-1256 — is refused with a plain message unless the user
    explicitly chooses that encoding, so Arabic names are never
    silently mangled or dropped behind a success message. An
    explicit choice is honoured strictly: bytes that do not decode
    in the chosen encoding are refused, never replaced.
    """
    if data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise ValidationError(
            "this is an Excel workbook, not CSV; "
            "export CSV from Excel (Save As CSV) and import that; nothing was imported"
        )
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        # Excel Unicode Text, tab-separated. A truncated copy or a
        # lone surrogate is a damaged file, refused plainly below --
        # never a raw codec error the user cannot act on.
        return _decode_utf16(data, "utf-16")
    if len(data) >= 4 and b"\x00" in data:
        # UTF-16 without BOM: every second byte is NUL for Latin text.
        pairs = len(data) // 2
        if data[1::2].count(0) > pairs * 3 // 4:
            return _decode_utf16(data, "utf-16-le")
        if data[0::2].count(0) > pairs * 3 // 4:
            return _decode_utf16(data, "utf-16-be")
    if encoding and encoding.lower().replace("_", "-") in ("windows-1256", "cp1256"):
        undefined = sorted({b for b in data if b in (0x81, 0x8D, 0x8F, 0x90, 0x9D)})
        if undefined:
            named = ", ".join(f"0x{b:02x}" for b in undefined)
            raise ValidationError(
                f"undefined Windows-1256 "
                f"byte(s) {named}; fix the file in Excel and export again; "
                "nothing was imported and no character was guessed"
            )
    if encoding is None:
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError(
                "this file is not UTF-8; it may be an Arabic Windows Excel "
                "export (Windows-1256). Choose the file encoding explicitly "
                "(for example windows-1256) or re-export as UTF-8; nothing "
                "was imported and no name was guessed"
            ) from None
    if any(ord(char) < 32 or ord(char) == 127 for char in encoding):
        # A forged form value such as "utf-8\x00" makes bytes.decode
        # raise a raw ValueError; refuse the choice by name instead,
        # without echoing the invisible character into the message.
        raise ValidationError(
            "the chosen encoding contains invisible control characters; "
            "check the encoding choice or re-export as UTF-8; "
            "nothing was imported"
        )
    try:
        return data.decode(encoding)
    except (UnicodeDecodeError, UnicodeError, LookupError, ValueError):
        raise ValidationError(
            f"the chosen encoding "
            f"'{encoding}' cannot read this file; check the encoding choice "
            "or re-export as UTF-8; nothing was imported"
        ) from None


def shield_csv_nul(text: str) -> tuple[str, str]:
    """Hide NUL characters from the csv parser, reversibly.

    Python 3.10's csv reader raises ``_csv.Error: line contains NUL``
    for the whole file before any row can be judged, while later
    versions hand the cell through and row validation refuses it
    naming the cell. A damaged/binary copy saved as CSV must behave
    the same on every supported Python: the bad row fails naming its
    cell and the good rows still enter. So each NUL is swapped for a
    private-use sentinel the file does not already contain before
    parsing, and restored in the parsed cells (see
    ``unshield_csv_nul``) so validation sees the real character and
    names the cell. Returns ``(parse_text, sentinel)``; the sentinel
    is empty when the text carries no NUL.
    """
    if "\x00" not in text:
        return text, ""
    for code in range(0xE000, 0xF900):
        sentinel = chr(code)
        if sentinel not in text:
            return text.replace("\x00", sentinel), sentinel
    # Every private-use code point already present: fall back to a
    # two-character sentinel built from the first of them.
    sentinel = "\ue000\ue000"
    while sentinel in text:
        sentinel += "\ue000"
    return text.replace("\x00", sentinel), sentinel


def unshield_csv_nul(value: str, sentinel: str) -> str:
    """Restore NUL characters hidden by ``shield_csv_nul``."""
    return value.replace(sentinel, "\x00") if sentinel else value


def read_csv_rows(
    text: str, required: tuple[str, ...], optional: tuple[str, ...] = ()
) -> tuple[list[ImportRow], list[RowProblem]]:
    """Split CSV text into good rows and per-line problems.

    A UTF-8 BOM and spaces around header names (both ordinary
    spreadsheet exports) are accepted. Blank lines at the end are
    ignored (a trailing newline is not a missing person), but a
    blank line between rows is reported as a possibly missing line,
    and a row of empty cells names its first required cell. A row
    with too few cells names the first missing cell;
    an empty required cell names itself; an exact repeat of an
    earlier row is reported as a duplicate of that line and kept
    out, so re-importing a fixed file never creates copies.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValidationError("the file is empty; export it again with its header row")
    # strict=True: an unclosed quote must stop the file plainly, not
    # swallow every following row into one cell in silence. The
    # field-size limit is raised to the file's own length for this
    # read only, so a very long note imports whole instead of
    # crashing or being truncated; the file is already in memory.
    # A semicolon-separated export (ordinary from European/Arabic
    # Excel locales) is read as columns, not one wide cell: when the
    # header line carries semicolons and no comma, ';' is the
    # delimiter. A comma header keeps RFC 4180 commas.
    header_line = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
    delimiter = (
        "\t"
        if "\t" in header_line
        else ";"
        if ";" in header_line and "," not in header_line
        else ","
    )
    parse_text, nul_sentinel = shield_csv_nul(text.lstrip("\ufeff"))
    reader = csv.reader(io.StringIO(parse_text), strict=True, delimiter=delimiter)
    previous_limit = csv.field_size_limit()
    csv.field_size_limit(max(previous_limit, len(text)))
    try:
        rows = []
        start_lines = []
        previous_line = 0
        for raw in reader:
            # Physical line where this row starts: a quoted cell may
            # contain newlines (RFC 4180), so counting rows would
            # report every later problem on the wrong line.
            start_lines.append(previous_line + 1)
            previous_line = reader.line_num
            rows.append([unshield_csv_nul(cell, nul_sentinel) for cell in raw])
    except csv.Error as error:
        raise ValidationError(
            f"line {reader.line_num}: unclosed quote or malformed CSV "
            f"({error}); fix the quoting on that line and import again, "
            "nothing was imported from this file"
        ) from None
    finally:
        csv.field_size_limit(previous_limit)
    header = [cell.strip().lstrip("\ufeff").strip() for cell in rows[0]]
    known = set(required) | set(optional)
    missing = [name for name in required if name not in header]
    unknown = [name for name in header if name not in known]
    if missing or unknown or len(header) != len(set(header)):
        parts = []
        if missing:
            parts.append(f"missing column(s): {', '.join(missing)}")
        if unknown:
            # Never echo an invisible character (a NUL in a damaged
            # header) raw into the message; name it by code point.
            named = [
                "".join(char if char.isprintable() else f"(U+{ord(char):04X})" for char in name)
                for name in unknown
                if name
            ]
            if named:
                parts.append(f"unknown column(s): {', '.join(named)}")
            if len(named) != len(unknown):
                parts.append("an empty column name (trailing comma in the header?)")
        if len(header) != len(set(header)):
            parts.append("a column name appears twice")
        raise ValidationError(
            "header does not match: "
            + "; ".join(parts)
            + f"; expected columns: {', '.join(required + optional)}"
        )
    good: list[ImportRow] = []
    problems: list[RowProblem] = []
    seen: dict[tuple[str, ...], int] = {}
    first_required = required[0] if required else header[0]
    last_data = max(
        (i for i, raw in enumerate(rows) if any(cell.strip() for cell in raw)), default=0
    )
    for position, raw in enumerate(rows[1:], start=1):
        index = start_lines[position]
        if not raw or all(not cell.strip() for cell in raw):
            if position < last_data and len(raw) <= 1:
                problems.append(
                    RowProblem(
                        index,
                        f"line {index}: blank line inside the file, possibly a "
                        "missing line; check the source sheet",
                    )
                )
            elif position < last_data:
                problems.append(
                    RowProblem(
                        index,
                        f"line {index}: every cell is empty, starting with "
                        f"required '{first_required}'; fill it or delete the row",
                    )
                )
            continue
        if len(raw) < len(header):
            cell = header[len(raw)]
            problems.append(
                RowProblem(
                    index,
                    f"line {index}: "
                    f"cell '{cell}' is missing; the row has {len(raw)} of "
                    f"{len(header)} cells",
                )
            )
            continue
        if len(raw) > len(header):
            trailing = len(raw) == len(header) + 1 and not raw[-1].strip()
            hint = (
                "a trailing comma at the end of the line; delete it"
                if trailing
                else "check for a comma inside a value that needs quotes"
            )
            problems.append(
                RowProblem(index, f"line {index}: {len(raw) - len(header)} extra cell(s); {hint}")
            )
            continue
        cells = {name: value.strip() for name, value in zip(header, raw, strict=True)}
        empty = [name for name in required if not cells.get(name)]
        if empty:
            problems.append(
                RowProblem(
                    index,
                    f"line {index}: "
                    f"required cell(s) empty: {', '.join(empty)}; "
                    "fill every named cell, the program fills none",
                )
            )
            continue
        key = tuple(cells[name] for name in header)
        if key in seen:
            problems.append(
                RowProblem(index, f"line {index}: duplicate of line {seen[key]}, skipped")
            )
            continue
        seen[key] = index
        good.append(ImportRow(line=index, cells=cells))
    return good, problems


def parse_day_cell(value: str, field: str, line: int) -> date:
    """One ISO date cell, or a plain error showing the wanted shape.

    05/01/2026 is refused, not guessed: day-first and month-first
    countries read it differently, so the message shows the ISO
    example 2026-01-05 and lets the user confirm the real date.
    """
    text = value.strip() if isinstance(value, str) else ""
    try:
        return parse_date(text, field)
    except ValidationError:
        raise ValidationError(
            f"line {line}: '{field}' must be "
            f"an ISO date like 2026-01-05 (YYYY-MM-DD), not {value!r}; "
            "check which day was meant instead of guessing"
        ) from None


def _cell_error(value: object, field: str, line: int, wanted: str) -> ValidationError:
    return ValidationError(
        f"line {line}: '{field}' must be {wanted}, not {value!r}; "
        "fix the cell in the source sheet instead of guessing"
    )


def parse_email_cell(value: str, field: str, line: int) -> str:
    """One plain email address, kept as written, or a named refusal.

    A display-name form (``Sam <sam@example.org>``), a missing
    domain dot, doubled dots or spaces are refused by line and
    cell: silently extracting or repairing an address could mail
    the wrong person. No country or provider rule is claimed; this
    is only the ordinary ``name@domain.tld`` shape.
    """
    text = value.strip() if isinstance(value, str) else ""
    local, at, domain = text.partition("@")
    labels = domain.split(".")
    ok = (
        bool(at)
        and "@" not in domain
        and bool(local)
        and not any(ch.isspace() or ch in '<>(),;:"[]\\' for ch in text)
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in text
        and len(labels) >= 2
        and all(label and not label.startswith("-") and not label.endswith("-") for label in labels)
        and len(labels[-1]) >= 2
        and labels[-1].isalpha()
    )
    if not ok:
        raise _cell_error(value, field, line, "an email like sam@example.org")
    return text


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def parse_phone_cell(value: str, field: str, line: int) -> str:
    """One phone number in its written form, never mangled.

    An optional leading ``+`` (kept), digits, and spaces, dashes or
    parentheses between digit groups are accepted exactly as
    written, leading zero included; Arabic-Indic digits are read
    as the same digits. Letters, an extension, a second ``+`` or
    fewer than 7 / more than 15 digits are refused by line and
    cell rather than stripped into a different number. The digit
    bounds are a plain sanity check documented here, not a
    country rule: no country numbering plan is claimed.
    """
    text = value.strip() if isinstance(value, str) else ""
    normalized = text.translate(_ARABIC_DIGITS)
    digits = [ch for ch in normalized if ch.isdigit()]
    body = normalized[1:] if normalized.startswith("+") else normalized
    ok = (
        bool(body)
        and "+" not in body
        and all(ch.isdigit() or ch in " -()" for ch in body)
        and body[0].isdigit()
        and body[-1].isdigit()
        and 7 <= len(digits) <= 15
    )
    if not ok:
        raise _cell_error(
            value, field, line, "a phone number like +20 100 123 4567 or 0100-123-4567"
        )
    return normalized


def parse_name_cell(value: str, field: str, line: int) -> str:
    """One person's name: at least one letter, kept as written.

    A cell of only spaces, punctuation or digits (``---``, ``123``)
    is a placeholder, not a person; importing it would create a
    nameless record nobody can find again, so it is refused by
    line and cell. Surrounding spaces are trimmed; the name
    itself, Arabic or Latin, is preserved exactly.
    """
    text = value.strip() if isinstance(value, str) else ""
    if not any(ch.isalpha() for ch in text):
        raise _cell_error(value, field, line, "a name with letters, like Sam Lee")
    return text


def parse_status_cell(value: str, field: str, line: int, allowed: tuple[str, ...]) -> str:
    """One status from the documented set, in its canonical spelling.

    Surrounding spaces and letter case are ordinary spreadsheet
    variation, so `` Open `` reads as the documented ``open``;
    anything outside the set (``opened``, ``pending-review`` when
    not documented) is refused by line and cell with the allowed
    set listed, never mapped to a near status by guessing.
    """
    text = value.strip() if isinstance(value, str) else ""
    for status in allowed:
        if text.casefold() == status.casefold():
            return status
    raise _cell_error(value, field, line, f"one of the documented statuses: {', '.join(allowed)}")


def file_fingerprint(data: bytes) -> str:
    """Content identity of one import file: its SHA-256 hex digest.

    The same bytes always give the same fingerprint whatever the
    file is renamed to, and any changed byte gives a different one,
    so the main import path can record which exact file was applied
    and refuse the same file a second time instead of doubling
    numbers or charging a client twice.
    """
    if not isinstance(data, (bytes, bytearray)):
        raise ValidationError("file content must be bytes to fingerprint it")
    return hashlib.sha256(bytes(data)).hexdigest()


def file_id(data: bytes) -> str:
    """Short human file number naming one exact file content."""
    return f"file-{file_fingerprint(data)[:12]}"


def duplicate_file_message(fid: str, name: str) -> str:
    """Plain refusal when the same file is offered a second time."""
    return (
        f"{name} ({fid}) was already applied; this copy is rejected and nothing was applied twice"
    )


def import_outcome_summary(imported: int, failed: int) -> str:
    """Honest outcome line: nothing entered is never called applied."""
    for count in (imported, failed):
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValidationError("import counts must be whole numbers, zero or more")
    if imported == 0:
        return f"not applied: nothing entered (imported=0, failed={failed})"
    return f"applied (imported={imported}, failed={failed})"
