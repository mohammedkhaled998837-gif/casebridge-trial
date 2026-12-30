"""Shared clinic screen helpers and page accessibility pass."""

import html
import inspect
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import clinic_currency, settings
from .errors import CasebridgeError

ACTOR = "screen"


def _backup_name(raw: str) -> str:
    name = (raw or "").strip() or "backup.json"
    if Path(name).name != name or not name.startswith("backup") or not name.endswith(".json"):
        raise CasebridgeError(
            "backup_name must be a backup file name such as backup.json "
            "or backup-20260812-101500.json in the database folder"
        )
    return name


def _int_field(form: dict[str, str], name: str) -> int:
    """A numeric form field, refused by name instead of raw ValueError."""
    raw = (form.get(name) or "").strip()
    if "_" in raw:
        raise CasebridgeError(f"{name} must be a plain whole number without underscores: {raw!r}")
    try:
        return int(raw)
    except ValueError:
        raise CasebridgeError(f"{name} must be a whole number: {raw!r}") from None


def _picker(field: str, label: str, options: str, *, required: bool = True) -> str:
    """Choose a person/case by name: a search box filters the picker.

    The select submits the record id, but the user sees and searches
    names/titles, never types a bare number. Optional pickers keep an
    explicit empty choice; an empty clinic says so instead of offering
    a number to guess.
    """
    empty_label = "No person" if field == "person_id" else "No case"
    none_label = (
        "No people yet — import or add a person first"
        if field == "person_id"
        else "No cases yet — accept a request and open a case first"
    )
    if not options:
        options = f'<option value="">{none_label}</option>'
    if not required:
        options = f'<option value="">{empty_label}</option>' + options
    req = " required" if required else ""
    return (
        f'<label>Search {label} by name <input type="search" name="{field}_search" '
        f'placeholder="Type part of the name" '
        f"oninput=\"pickerFilter(this,'{field}')\"></label>"
        f'<label>{label} <select name="{field}"{req}>{options}</select></label>'
    )


def _require_cancel_confirm(form: dict[str, str]) -> None:
    """Cancelling needs the tick that shows name/time first."""
    if form.get("confirm_cancel") != "yes":
        raise CasebridgeError(
            "confirm_cancel: tick the confirmation showing the name and time before cancelling"
        )


def _cancel_confirm_label(text: str) -> str:
    return (
        '<label><input type="checkbox" name="confirm_cancel" value="yes" '
        f"required> {html.escape(text)}</label>"
    )


def _clinic_currency(screen: Any) -> str:
    # The database's one saved clinic currency wins; the choices
    # file declares it until the first save records it there.
    return clinic_currency.saved_currency(screen.store.conn) or str(
        screen.choices().clinic_currency or ""
    )


def _clinic_timezone(screen: Any) -> str:
    """Clinic timezone from choices; "" until choices are entered.

    Choices not entered yet or unreadable (a named CasebridgeError
    from load_user_choices) means no clinic zone is known: callers
    fall back to the device date / UTC instead of the page
    crashing. The choices page itself still reports the underlying
    problem by name. An unexpected error is a bug, not "not set
    yet", so it is not swallowed here.
    """
    try:
        return str(screen.choices().clinic_timezone or "")
    except CasebridgeError:  # choices unavailable: no zone known yet
        return ""


def _money_field(form: dict[str, str], name: str, currency: str = "") -> int:
    """Money form field in the chosen currency's minor units."""
    try:
        return settings.parse_money_minor(form.get(name) or "", field=name, currency=currency)
    except ValueError as exc:
        raise CasebridgeError(str(exc)) from None


def _form_dispatch(
    screen: Any,
    path: str,
    form: dict[str, str],
    actor: str,
    routes: tuple[tuple[str, Callable[..., Any], str, tuple[str, ...]], ...],
) -> str | None:
    """Run one declared form route: ``(path, function, message, fields)``.

    Each field is read from the form by the function's own annotation:
    ``int`` fields through :func:`_int_field`, ``int | None`` fields
    optional, everything else as text. A field name ending in ``?``
    is optional in the form and falls back to the parameter default
    (empty text becomes ``None`` for a ``None`` default). The message
    is formatted from the result record. Returns ``None`` when no
    route claims ``path``.
    """
    for route, function, message, fields in routes:
        if path != route:
            continue
        parameters = inspect.signature(function).parameters
        kwargs: dict[str, Any] = {}
        for field in fields:
            optional = field.endswith("?")
            name = field.removesuffix("?")
            parameter = parameters[name]
            annotation = parameter.annotation
            if annotation is int or annotation == "int":
                kwargs[name] = _int_field(form, name)
            elif str(annotation) == "int | None":
                kwargs[name] = _int_field(form, name) if form.get(name) else None
            elif optional:
                default = parameter.default
                kwargs[name] = (
                    form.get(name) or None if default is None else form.get(name, default)
                )
            else:
                kwargs[name] = form[name]
        result = function(screen.store, actor, **kwargs)
        return message.format_map(result).strip()
    return None


def _looks_like_cp1256_mojibake(text: str) -> bool:
    """Arabic cp1256 bytes pasted as latin-1 form long high-char runs.

    A legitimate accented Latin name (Jose, Francois) carries isolated
    accents between ASCII letters; an Arabic word in cp1256 is a run
    of three or more consecutive high bytes. Only the run is refused.
    """
    run = 0
    for ch in text:
        run = run + 1 if "\u0080" <= ch <= "\u00ff" else 0
        if run >= 3:
            return True
    return False


_FIELD_EN = {
    "person_id": ("Person number", "1"),
    "staff_id": ("Staff number", "1"),
    "backup_name": ("Backup file name", "backup-20260812-101500.json"),
    "name": ("Name", "Mona Ali"),
    "full_name": ("Full name", "Mona Ali"),
    "amount_cents": ("Amount", "75 = 75.00 whole units"),
    "eligibility_base_cents": ("Base income limit", "1800 = 1800.00 whole units"),
    "monthly_income_cents": (
        "Monthly income (2100 = 2100.00 whole units)",
        "2100 means 2100.00 whole units",
    ),
    "household_size": ("People in household", "3"),
    "received_on": ("Date received", "2026-01-05"),
    "languages": ("Languages", "ar,en"),
    "language": ("Language", "ar"),
    "interpreter_id": ("Interpreter number", "1"),
    "matter_id": ("Case number", "1"),
    "intake_id": ("Request number", "1"),
    "claim_id": ("Claim number", "1"),
    "disbursement_id": ("Payment number", "1"),
    "confirm_cancel": ("Cancel confirmation", "tick the box showing the name and time"),
}


def _plain_error(message: str) -> str:
    """Plain-English field name + example first; technical detail kept after."""
    for needle, hint in _STATE_EN:
        if needle in message:
            return f"{hint}. ({message})"
    for field, (label, example) in sorted(_FIELD_EN.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"(?<![a-z_]){field}(?![a-z_])", message):
            return f"Problem in the {label} field — a correct example: {example}. ({message})"
    if "non-blank" in message or "must be" in message:
        return f"A required field is empty or wrong — fill it in following the example. ({message})"
    return message


_STATE_EN = (
    ("without underscores", "A whole number with no underscores — digits only"),
    (
        "ends_at must be after starts_at",
        "The end time is before the start as an actual moment — check the "
        "daylight-saving change and the time zone",
    ),
    ("is in the past", "That time is in the past — choose a coming time"),
    (
        "nonexistent local time",
        "That time does not exist on the clock-change day — choose another time",
    ),
    ("stale", "The page is old and changed in another tab — reload the page and try again"),
    (
        "readonly database",
        "The database was replaced by a restore — reload the page or restart the screen",
    ),
    ("database is locked", "The database is locked by another program — wait a moment and retry"),
    ("already exists", "It already exists — no second copy was made"),
    ("already applied", "This file was already applied — it was not applied again"),
    ("only open intakes", "This request is not open for editing or cancelling now"),
    ("no screening to reset", "There is no check to undo on this request"),
    ("before the matter opened", "The date is before the case opened — check the date"),
    ("before opened", "The date is before the case opened — check the date"),
    ("is paid", "Already paid — undo the payment first if you want to change it"),
    ("while paid", "Paid — undo the payment first"),
    ("matter is closed", "The case is closed — reopen it first if the work continues"),
    ("is closed", "Closed now"),
    ("inactive", "That staff member is stopped — choose a working staff member"),
    ("not active", "Not working now — choose someone who is working"),
    ("not found", "Not found — check the number"),
    ("duplicate", "Duplicate — it already exists"),
    ("overlap", "There is a time clash with something else"),
    ("conflict", "There is a conflict to settle first"),
    ("nothing to apply", "There is no preview to apply — make a preview first"),
)
_DATE_FIELDS = (
    "received_on",
    "opened_on",
    "due_on",
    "closed_on",
    "expense_on",
    "incurred_on",
    "today",
    "on",
)
# Whole-number fields; money fields (``*_cents``) are typed in
# ``_a11y_page`` with a step of one minor unit of the currency.
_NUMBER_FIELDS = (
    "household_size",
    "eligibility_borderline_percent",
    "staff_capacity",
    "small_cell_threshold",
    "attention_within_days",
)


def _a11y_page(page: str, message: str, currency: str = "") -> str:
    """Viewport/CSS/landmarks, announced message, input types,
    required marks, ltr isolation for codes.

    Money inputs get ``step`` of one minor unit of the clinic
    currency (JPY 1, EGP 0.01, KWD 0.001): ``type="number"``
    defaults to step 1, so the browser refused 75.500 before the
    form reached the server. A money input that already carries a
    step keeps it -- grant money is in the grant's own currency,
    unknown when the page renders, and carries ``step="any"``.
    """
    try:
        exponent = settings.currency_exponent(currency)
    except ValueError:
        # Broken currency choice: the server refuses money naming
        # the code; the browser must not block the form first.
        money_step = "any"
    else:
        money_step = "1" if exponent == 0 else "0." + "0" * (exponent - 1) + "1"
    page = page.replace(
        '<meta charset="utf-8">',
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<style>body{font-family:sans-serif;line-height:1.6;margin:1em;max-width:60em}"
        "label{display:block;margin:.4em 0}input,select,textarea,button{font-size:1rem;"
        "padding:.45em;min-height:2.6em}:focus-visible{outline:3px solid #005fcc;"
        "outline-offset:2px}.req{color:#b00020;font-weight:bold}"
        ".print-summary{display:none}"
        # Print shows only the names-hidden summary: hide the whole
        # page around it (today list, result message, every section),
        # not just forms, so no client name/phone/income reaches paper.
        "@media print{body>*:not(main),main>*:not(.print-summary)"
        "{display:none!important}"
        ".print-summary{display:block!important}}</style>"
        "<script>function pickerFilter(box,field){"
        "var q=box.value.trim().toLowerCase();"
        "document.querySelectorAll('select[name=\"'+field+'\"]').forEach(function(sel){"
        "[...sel.options].forEach(function(o){"
        "o.hidden=!!q&&o.value!==''&&!o.textContent.toLowerCase().includes(q);});});}"
        "</script>",
    )
    role = "alert" if message.startswith("error") else "status"
    print_class = ' class="print-hide"' if message.startswith("preview:") else ""
    page = page.replace(
        f"<p>{html.escape(message)}</p>",
        f'<p id="result"{print_class} role="{role}" aria-live="polite" tabindex="-1">'
        f"<bdi>{html.escape(message)}</bdi></p>",
    )
    if message:
        page = page.replace(
            "</html>", "<script>document.getElementById('result').focus();</script></html>"
        )
    page = page.replace(
        '<progress id="busy" hidden>', '<progress id="busy" hidden aria-label="Working">'
    )
    page = page.replace(
        "<h1>Clinic day</h1>",
        '<a href="#main">Skip to content</a><header><h1>Clinic day</h1></header><main id="main">',
    )
    page = page.replace("</details>", "</details></main>", 1)

    # Input types/modes by field name.
    def _typed(match: re.Match[str]) -> str:
        tag, name = match.group(0), match.group(1)
        if name == "file" and "accept=" not in tag:
            return tag.replace("<input", '<input accept=".csv,.txt,.tsv"', 1)
        if 'type="' in tag:
            return tag
        if name in _DATE_FIELDS:
            return tag.replace("<input", '<input type="date" dir="ltr"', 1)
        if name.endswith("_cents"):
            step = "" if "step=" in tag else f' step="{money_step}"'
            return tag.replace(
                "<input", f'<input type="number" inputmode="decimal" dir="ltr"{step}', 1
            )
        if name in _NUMBER_FIELDS or name.endswith("_id"):
            return tag.replace("<input", '<input type="number" inputmode="numeric" dir="ltr"', 1)
        if name in (
            "languages",
            "language",
            "starts_at",
            "ends_at",
            "confirm",
            "backup_name",
            "country",
        ):
            return tag.replace("<input", '<input dir="ltr" autocomplete="off"', 1)
        if name == "contact":
            return tag.replace("<input", '<input inputmode="email" autocomplete="email"', 1)
        if name in ("name", "full_name"):
            return tag.replace("<input", '<input autocomplete="name"', 1)
        if name == "file":
            return tag.replace("<input", '<input accept=".csv,.txt,.tsv"', 1)
        return tag

    page = re.sub(r'<input[^>]*name="([a-z_]+)"[^>]*>', _typed, page)

    # Visible required marks: * on the label holding a required field.
    def _mark(match: re.Match[str]) -> str:
        label = match.group(0)
        if "required" in label and 'class="req"' not in label:
            return label.replace(
                "<label>", '<label><span class="req" aria-hidden="true">* </span>', 1
            )
        return label

    page = re.sub(r"<label>.*?</label>", _mark, page, flags=re.S)
    page = page.replace(
        "<h2>0. Clinic choices</h2>",
        "<h2>0. Clinic choices</h2><p>Fields marked * are required.</p>",
    )
    return page
