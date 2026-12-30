# Casebridge other-program files (task-46) — current main 2248b35

Breaker only: no fix, no merge (sole merger merges), no full test.
Files generated as bytes exactly as the other program writes them and
imported through `csv_import.import_csv_file` (same decode path the
screen upload uses). Hand totals computed before running.

## Passed, exact names, hand totals matched

| File | Result |
|---|---|
| Excel Windows-1256, comma, CRLF, Arabic names, no encoding choice | REJECTED, Arabic/English message naming Windows-1256, nothing imported |
| Same file, wrong choice utf-8 | REJECTED, message names chosen encoding, nothing imported |
| Same file, choice windows-1256 | imported=2 failed=0; سارة علي / ليلى حسن exact |
| Same file again | REJECTED already applied file_id, count unchanged |
| LibreOffice semicolon + UTF-8 BOM + CRLF + quoted `;` in contact | imported=2 failed=0 |
| Excel UTF-8 BOM + comma + CRLF + quoted comma in name | imported=1, `Nasser, Karim` exact |
| European Excel Windows-1256 + semicolon, no choice | REJECTED naming Windows-1256 |
| Same, choice windows-1256 | imported=1, منى خالد exact |

Persons after all: 6. Income sum 865000 = hand 360000+200000+175000+130000.
Household sum 23 = hand 7+8+5+3. Export contains exact Arabic names,
no replacement character.

## Defects for the fixer

1. Excel "Unicode Text" (UTF-16LE BOM, tab-separated) is rejected with
   the Windows-1256 suggestion — wrong diagnosis; user following it
   still fails. Message should name UTF-16 when BOM FF FE is present,
   or support it.
2. An .xlsx renamed .csv gets the same Windows-1256 suggestion; with
   windows-1256 chosen, the unknown-column error dumps raw binary
   garbage (zip bytes decoded) into the message. Reject PK zip magic
   with a plain "this is an Excel workbook, export CSV" message.
3. Undefined Windows-1256 byte 0x81 in a name imports silently mapped
   to U+067E (پ) instead of a clear reject — a character the user
   never typed enters the record.

Unmeasured: real browser upload walk = ?, full test = ? (forbidden
until defects closed), merge = ?.
