"""Clinic screen topic: import."""

import csv
import io
import secrets
from typing import Any

from . import csv_import, intakes
from .errors import CasebridgeError
from .import_files import decode_csv_bytes, shield_csv_nul
from .screen_common import _clinic_currency, _int_field, _looks_like_cp1256_mojibake, _picker


def page_search(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    return f"""<h2>Find a person</h2>
<form method="post" action="/search-persons"><input type="hidden" name="token" value="{token}">
<label>Part of name <input name="query"></label>
<label>Language like ar <input name="language" placeholder="ar"></label>
<label>Most results <input name="limit" value="50"></label>
<button>Search</button></form>
"""


def page_import(screen: Any, ctx: dict[str, Any]) -> str:
    token = ctx["token"]
    apply_form = ctx["apply_form"]
    person_picker = _picker("person_id", "Person", ctx["person_options"])
    return f"""<h2>2. Import people: preview before applying</h2>

<form method="post" action="/import-preview" enctype="multipart/form-data" onsubmit="showBusy()">
<input type="hidden" name="token" value="{token}">
<label>CSV file from another program <input type="file" name="file"></label>
<label>Or paste CSV text<br><textarea name="text" rows="6" cols="70"></textarea></label>
<label>Encoding (for uploaded file) <select name="encoding">
<option value="">UTF-8</option>
<option value="windows-1256">Windows-1256 Arabic</option></select></label>
<button>Preview</button></form>
{apply_form}
<form method="post" action="/edit-person"><input type="hidden" name="token" value="{token}">
{person_picker}
<label>Correct name (blank = current) <input name="full_name"></label>
<label>Contact (blank = keep current) <input name="contact"></label>
<label>Language <input name="language" placeholder="ar"></label>
<label>People in household <input name="household_size"></label>
<label>Monthly income (2100 = 2100.00 whole units) <input name="monthly_income_cents"></label>
<button>Edit person (blank stays as is)</button></form>
"""


def handle_import(
    screen: Any, path: str, form: dict[str, str], file_bytes: bytes | None, actor: str
) -> str | None:
    if path == "/search-persons":
        found = intakes.list_persons(
            screen.store,
            query=form.get("query", ""),
            language=form.get("language") or None,
            limit=_int_field(form, "limit") if form.get("limit") else 50,
        )
        lines = "; ".join(f"person id={r['id']} {r['full_name']} ({r['language']})" for r in found)
        return f"search results={len(found)} {lines}".strip()
    if path == "/import-preview":
        if file_bytes:
            # Encoding choice applies to uploaded bytes, the only
            # place file bytes still exist.
            text = decode_csv_bytes(file_bytes, form.get("encoding") or None)
        else:
            pasted = form.get("text", "")
            if any("\udc80" <= ch <= "\udcff" for ch in pasted):
                text = decode_csv_bytes(
                    pasted.encode("utf-8", "surrogateescape"), form.get("encoding") or None
                )
            elif _looks_like_cp1256_mojibake(pasted):
                raise CasebridgeError(
                    "pasted text looks like Windows-1256 bytes decoded as latin-1 "
                    "(mojibake); upload the file itself and choose windows-1256 "
                    "encoding instead of pasting"
                )
            else:
                # Browser already decoded pasted text; applying an
                # encoding again would double-encode Arabic names.
                text = pasted
        if not text.strip():
            raise CasebridgeError("choose a CSV file to upload or paste CSV text")
        # The preview is bound to the clinic currency it was read
        # in: amounts mean minor units of that currency, so applying
        # after the currency changes would silently reinterpret
        # every amount at another exponent (2100 JPY previewed,
        # 2,100,000 KWD minor units stored). Apply refuses instead.
        currency = _clinic_currency(screen)
        preview_id = secrets.token_urlsafe(9)
        screen.preview[preview_id] = (text, currency)
        while len(screen.preview) > 8:
            screen.preview.pop(next(iter(screen.preview)))
        result = csv_import.preview_csv_text(screen.store, actor, "persons", text, currency)
        header_line = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
        delimiter = (
            "\t"
            if "\t" in header_line
            else ";"
            if ";" in header_line and "," not in header_line
            else ","
        )
        # Shield NUL from the parser (Python 3.10 refuses the whole
        # line); the preview already names the bad cell, and the
        # sample rows shown here mark it with the replacement char.
        parse_text, nul_sentinel = shield_csv_nul(text.lstrip("\ufeff"))
        csv_rows = [list(row) for row in csv.reader(io.StringIO(parse_text), delimiter=delimiter)]
        shown = " | ".join(", ".join(row) for row in csv_rows[1:4])
        if nul_sentinel:
            shown = shown.replace(nul_sentinel, "\ufffd")
        problems = [str(failure["message"]) for failure in result["failures"]]
        return (
            f"preview: {result['imported'] + result['failed']} data rows "
            f"(would import {result['imported']}, fail {result['failed']}) [{shown}] "
            f"errors: {'; '.join(problems) or 'none'}; nothing applied yet; "
            f"amounts read in {currency or 'the unchosen clinic currency'} "
            f"preview_id={preview_id}"
        )
    if path == "/import-apply":
        preview_id = form.get("preview_id", "")
        if preview_id:
            waiting = screen.preview.pop(preview_id, None)
        elif len(screen.preview) == 1:
            waiting = screen.preview.pop(next(iter(screen.preview)))
        elif screen.preview:
            raise CasebridgeError(
                "preview identity missing: several previews are waiting; "
                "apply from the tab that previewed your file"
            )
        else:
            waiting = None
        if waiting is None:
            return "nothing to apply; preview first"
        text, preview_currency = waiting
        currency = _clinic_currency(screen)
        if currency != preview_currency:
            raise CasebridgeError(
                f"clinic currency changed since this preview: amounts were "
                f"previewed in {preview_currency or 'the unchosen clinic currency'}, "
                f"the clinic currency is now {currency or 'not chosen'}; "
                f"nothing was applied -- preview the file again so the "
                f"amounts are read in the current currency before applying"
            )
        result = csv_import.import_csv_text(screen.store, actor, "persons", text, currency)
        return (
            f"imported={result['imported']} failed={result['failed']} "
            f"applied={result['applied']} file_id={result['file_id']}"
        )
    return None
